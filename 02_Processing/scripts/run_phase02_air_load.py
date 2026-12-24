"""
File: run_phase02_air_load.py
Layer: 02_Processing / Phase 2, Store+Act steps (Ingest -> Store -> Act, ADR 009)
Responsibility: loads one explicit phase1_output/ Air .xlsx directly into
                fact.air_shipments (input changed 2026-12-01 from a manual
                CSV export), using delete-then-insert per
                shipment_id, guarded by the same two safeguards as
                run_phase02_ocean_fcl_lcl_load.py:

  1. An ADR 016 shipment_id collision check (shipment_load_helpers.py --
     already generic, table_name-parameterized, reused as-is here with
     no changes).
  2. The same data-freshness safeguard on source_manifest_timestamp,
     same two-tier floor design (fact table MAX, backed by
     metadata.etl_files MAX for shipment_type='air'), compared by
     calendar day: same-day loads and re-runs are allowed (ADR 021).

ONE SCRIPT, NOT TWO, unlike Ocean's split-then-load pair: Air has no
container-split concept (AIR_EXPECTED_COLUMNS carries no container
field at all -- see claude/fact-air-shipments-design-draft.md Section 1),
so Phase 1 output already IS one row per shipment_id. There is no Store
step transformation to do -- this script reads Phase 1 output directly,
same as if Ocean's split step were the identity function.

COLUMN RENAME: Air's Phase 1 output still names the freshness column
"status_timestamp" (its own conversion table maps
Source_Manifest_Timestamp -> status_timestamp, diverging from Ocean's
own table -- see design doc Section 5 for why this is fixed HERE rather
than in the tested obfuscation conversion table). Renamed to
source_manifest_timestamp immediately after read, before anything else
touches the DataFrame.

MEASURE COLUMNS: gross_weight_kg and piece_count exist on the DDL but
NOT in Phase 1 output -- the source ERP carries neither for air
shipments in this pipeline (config.py's AIR_FLOAT_COLS is empty,
confirmed with Tolga 2026-09-30, not assumed). Both are added as
NULL for every row loaded by this script. See design doc Section 2 for
why this is deliberate and not a bug to fix here.

Requires: pip install psycopg2-binary python-dotenv (same as Ocean's
loader). Credentials read from environment variables via a local,
gitignored .env file next to this script.

Required environment variables:
    DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
"""

import argparse
import os
import sys
from pathlib import Path

import pandas as pd
import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import execute_values

sys.path.insert(0, str(Path(__file__).resolve().parent))
from script_help import FriendlyParser, confirm_or_exit, parse_or_show_help
from shipment_load_helpers import (
    LoadDecision, LoadRefused, check_shipment_load_safety, drop_rows_without_key, explain_failure,
    find_data_problems, find_unmatched_stored,
)

TABLE = "fact.air_shipments"
SHIPMENT_TYPE = "air"

# Column order matches the executed DDL exactly (information_schema.columns,
# ordinal_position). gross_weight_kg / piece_count are not in the source
# file -- added as None for every row at insert-tuple-build time, not
# listed as a Phase 1 source column.
COLUMNS = [
    "cargo_id", "position_id", "job_type_id", "operations_group_code",
    "operations_branch_code", "account_manager_id", "support_manager_id",
    "master_awb_no", "mother_carrier_code", "flight_number", "shipment_key",
    "booking_date", "departure_date", "arrival_date", "company_to_invoice_id",
    "shipper_id", "customer_id", "consignee_id", "departure_airport",
    "arrival_airport", "status_code_id", "source_manifest_timestamp",
    "gross_weight_kg", "piece_count", "shipment_id",
]

# Source columns actually present in the Phase 1 file -- COLUMNS minus
# the two measure placeholders, which this script adds itself.
SOURCE_COLUMNS = [c for c in COLUMNS if c not in ("gross_weight_kg", "piece_count")]

_INT = int
_FLOAT = float
_STR = str

# Same per-cell cleaning approach as Ocean's loader (see that module's
# clean_cell() docstring for why this can't be done once over the whole
# DataFrame): an ID column with even one blank cell is read as float64,
# so casting happens per cell, at insert time.
COLUMN_TYPES = {
    "cargo_id": _INT, "position_id": _INT, "job_type_id": _INT,
    "operations_group_code": _STR, "operations_branch_code": _STR,
    "account_manager_id": _INT, "support_manager_id": _INT,
    "master_awb_no": _STR, "mother_carrier_code": _STR, "flight_number": _STR,
    "shipment_key": _STR, "booking_date": _STR, "departure_date": _STR,
    "arrival_date": _STR, "company_to_invoice_id": _INT, "shipper_id": _INT,
    "customer_id": _INT, "consignee_id": _INT, "departure_airport": _INT,
    "arrival_airport": _INT, "status_code_id": _INT,
    "source_manifest_timestamp": _STR, "gross_weight_kg": _FLOAT,
    "piece_count": _INT, "shipment_id": _INT,
}


def clean_cell(value, caster):
    # pd.isna() covers every "empty" a cell can hold: None, NaN (blank
    # number or text) and NaT (blank date, which .xlsx input produces).
    if value is None or pd.isna(value):
        return None
    return caster(value)


class StaleLoadError(RuntimeError):
    """Raised when the incoming file is older than what's already loaded."""


class CollisionError(RuntimeError):
    """Raised on an ADR 016 shipment_id collision -- see shipment_load_helpers.py."""


AIR_DESCRIPTION = """Load one Phase 1 air workbook into fact.air_shipments.

Run it after run_phase01_air_obfuscation.py. Every check runs first. Then every
shipment_id in the file is deleted from the table and the file is inserted, in one
transaction. If anything fails, nothing is changed and the reasons are printed in
plain words.

The database login comes from DB_HOST, DB_PORT, DB_NAME, DB_USER and DB_PASSWORD
(environment variables or a local .env file)."""

AIR_EPILOG = """Example. Rehearse first; nothing is kept:
  python3 run_phase02_air_load.py \\
      --air-file ../phase1_output/Air-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx --dry-run

Then the real load: the same command without --dry-run. It first asks whether you ran
Phase 0 and Phase 1 for air, and only a y continues. Scripts and tests add --yes to skip it.

Rules
  - A file saved before the newest Phase 0 air file is refused: run Phase 1 for air again.
  - A row without a shipment_key is not loaded. The load lists it in plain words.
  - A stored shipment that has no match in the new file(s) stops the load, a dry run
    too, and every such shipment is listed with the reason. Two shipments match when the
    booking year, the shipment_key and the cargo number are all equal. There is no way
    past this stop: fix the source data and run the pipeline again.
  - A file from an earlier calendar day than the data already loaded is refused.
    A same-day re-run is allowed (ADR 021).
  - Every attempt, failed and dry runs included, is recorded in metadata.etl_runs.
Full run order: 07_Documentation/Run Guide.md"""


def stop_if_inputs_are_out_of_date(args: argparse.Namespace) -> None:
    """Refuse an air file that was saved before the newest Phase 0 air file (SHWX-00107)."""
    from input_freshness import newest_saved, stop_if_older

    stop_if_older(
        args.air_file, newest_saved(Path(__file__).resolve().parents[1] / "phase0_output", "Air-*.xlsx"),
        what="The air file", newer_what="Newest Phase 0 air file",
        earlier_step="run_phase01_air_obfuscation.py",
    )


def confirm_real_load(args: argparse.Namespace) -> None:
    """A real load asks once whether the Phase 1 step ran. A rehearsal never asks."""
    if args.dry_run:
        return
    from datetime import datetime

    if args.air_file.exists():
        described = f"{args.air_file.name}  (saved {datetime.fromtimestamp(args.air_file.stat().st_mtime):%Y-%m-%d %H:%M})"
    else:
        described = f"{args.air_file.name}  (file not found yet)"
    confirm_or_exit([
        "",
        "This is a REAL load into the database, not a rehearsal.",
        f"  Air file: {described}",
        "",
        "This script assumes the file is the Phase 1 air workbook written by",
        "run_phase01_air_obfuscation.py from the current Phase 0 air output, and that you reviewed it.",
        "A file from an earlier step, or one that was edited by hand, pollutes the fact table.",
        "",
        "Press y if you ran Phase 0 and Phase 1 for air and reviewed the file.",
        "Press n (or Enter) to stop, then run the earlier steps first.",
    ], args.yes)


def parse_args() -> argparse.Namespace:
    parser = FriendlyParser(
        description=AIR_DESCRIPTION,
        epilog=AIR_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--air-file", required=True, type=Path,
        help="Path to the Phase 1 Air-*.xlsx file to load (explicit -- no auto-pick).",
    )
    parser.add_argument(
        "--yes", action="store_true",
        help="Skip the question that asks whether the earlier step ran. For scripts "
             "and tests only. A rehearsal (--dry-run) never asks.",
    )
    parser.add_argument(
        "--initiated-by", default=os.environ.get("USER", "unknown"),
        help="Recorded in metadata.etl_runs.initiated_by. Defaults to $USER.",
    )
    parser.add_argument(
        "--debug", action="store_true",
        help="After the readable failure report, also show the Python traceback.",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Run every check (freshness, collisions) and report what "
             "would happen, but roll back instead of committing.",
    )
    return parse_or_show_help(parser)


def db_config_from_env() -> dict:
    load_dotenv()
    required = ["DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD"]
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError(
            f"Missing required environment variable(s): {', '.join(missing)}. "
            "Set them in a .env file next to this script, or export them "
            "before running."
        )
    return dict(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", 5432)),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
    )


def read_phase1_xlsx(path: Path) -> pd.DataFrame:
    """
    Reads the Phase 1 Air output exactly as Phase 1 writes it (.xlsx), so
    no manual CSV export sits between Phase 1 and this load.
    """
    if not path.exists():
        raise FileNotFoundError(f"No such file: {path}")
    if path.suffix.lower() != ".xlsx":
        raise ValueError(
            f"{path.name}: expected the Phase 1 Air .xlsx output, not a "
            f"{path.suffix or 'file without extension'} export."
        )
    df = pd.read_excel(path)
    # status_timestamp is the pre-rename name -- checked before the
    # general missing-column check below, since it's the one column
    # this function itself renames rather than expecting verbatim.
    if "status_timestamp" not in df.columns:
        raise ValueError(
            f"{path.name}: expected source column 'status_timestamp' "
            f"(Air's Phase 1 rename target, not yet renamed to "
            f"source_manifest_timestamp -- see this module's docstring)."
        )
    df = df.rename(columns={"status_timestamp": "source_manifest_timestamp"})
    missing = set(SOURCE_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"{path.name}: missing expected column(s): {sorted(missing)}")
    # Measure placeholders: not in the source file, added as NULL.
    df["gross_weight_kg"] = None
    df["piece_count"] = None
    return df


def check_freshness(cur, incoming_max_ts) -> None:
    cur.execute(f"SELECT MAX(source_manifest_timestamp) FROM {TABLE}")
    (primary_floor,) = cur.fetchone()

    cur.execute(
        "SELECT MAX(file_datetime) FROM metadata.etl_files "
        "WHERE shipment_type = %s AND status = 'success'",
        (SHIPMENT_TYPE,),
    )
    (secondary_floor,) = cur.fetchone()

    candidates = [ts for ts in (primary_floor, secondary_floor) if ts is not None]
    floor = max(candidates) if candidates else None

    # By calendar day: same-day loads and re-runs are always allowed,
    # whatever their time of day (ADR 021).
    if floor is not None and incoming_max_ts.date() < floor.date():
        raise StaleLoadError(
            f"Refusing to load into {TABLE}: incoming file's newest "
            f"source_manifest_timestamp ({incoming_max_ts}) is from an earlier day than "
            f"the current floor ({floor}). This needs a human decision, "
            f"not this script overriding the safeguard."
        )


def check_collisions(cur, df: pd.DataFrame) -> None:
    unique_shipments = df.drop_duplicates(subset=["shipment_id"])[
        ["shipment_id", "cargo_id", "position_id"]
    ]
    for _, row in unique_shipments.iterrows():
        decision = check_shipment_load_safety(
            cur, TABLE, int(row["shipment_id"]), int(row["cargo_id"]), int(row["position_id"])
        )
        if decision == LoadDecision.COLLISION:
            raise CollisionError(
                f"ADR 016 shipment_id collision in {TABLE}: shipment_id "
                f"{row['shipment_id']} already exists with a DIFFERENT "
                f"(cargo_id, position_id) than this file's "
                f"({row['cargo_id']}, {row['position_id']}). Halting -- "
                f"needs human investigation, never an automatic overwrite."
            )


def main() -> None:
    args = parse_args()
    stop_if_inputs_are_out_of_date(args)
    db_config = db_config_from_env()
    confirm_real_load(args)

    conn = psycopg2.connect(**db_config)
    conn.autocommit = False
    cur = conn.cursor()

    cur.execute(
        "INSERT INTO metadata.etl_runs (initiated_by, notes) VALUES (%s, %s) "
        "RETURNING run_id",
        (args.initiated_by, f"AIR={args.air_file.name}" + (" [DRY RUN]" if args.dry_run else "")),
    )
    (run_id,) = cur.fetchone()
    conn.commit()

    try:
        full_df = read_phase1_xlsx(args.air_file)
        incoming_max_ts = pd.to_datetime(full_df["source_manifest_timestamp"]).max()
        check_freshness(cur, incoming_max_ts)

        # Rows without a shipment_key are not loaded: they cannot be matched to a
        # stored shipment (ADR 020, section 7). They are listed, never silent.
        df, dropped, notice = drop_rows_without_key(full_df, args.air_file.name)
        if notice:
            print(notice)
        no_key_ids = {int(i) for i in dropped["shipment_id"]} - {int(i) for i in df["shipment_id"]}

        check_collisions(cur, df)

        # All data problems in plain words, before anything is written. A stored
        # shipment with no match in the new file stops the load, in a dry run
        # exactly as in a real one (ADR 020, section 7).
        problems = find_data_problems(cur, TABLE, df, COLUMNS)
        unmatched, replaced_ids = find_unmatched_stored(cur, [TABLE], [df], no_key_ids)
        problems += unmatched
        if problems:
            raise LoadRefused(problems)

        shipment_ids = sorted({int(i) for i in df["shipment_id"]} | set(replaced_ids))

        cur.execute(f"DELETE FROM {TABLE} WHERE shipment_id = ANY(%s)", (shipment_ids,))
        deleted = cur.rowcount

        rows = [
            tuple(clean_cell(row[col], COLUMN_TYPES[col]) for col in COLUMNS)
            for _, row in df.iterrows()
        ]
        col_list = ", ".join(COLUMNS)
        if rows:
            execute_values(cur, f"INSERT INTO {TABLE} ({col_list}) VALUES %s", rows)

        cur.execute(
            "INSERT INTO metadata.etl_files "
            "(run_id, file_name, file_datetime, shipment_type, status, row_count, processed_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, now())",
            (run_id, args.air_file.name, incoming_max_ts, SHIPMENT_TYPE, "success", len(df)),
        )

        verbs = ("would delete", "would insert") if args.dry_run else ("deleted", "inserted")
        print(
            f"{TABLE}: {verbs[0]} {deleted} existing row(s) for "
            f"{len(shipment_ids)} shipment_id(s), {verbs[1]} {len(rows)} row(s) "
            f"from {args.air_file.name}"
            + (f" ({len(full_df) - len(df)} row(s) without a shipment_key not loaded)" if len(full_df) != len(df) else "")
            + "."
        )

        if args.dry_run:
            conn.rollback()
            cur.execute(
                "UPDATE metadata.etl_runs SET run_end_ts = now(), status = 'dry_run' "
                "WHERE run_id = %s",
                (run_id,),
            )
            conn.commit()
            print(f"\nDRY RUN -- all checks passed, no data changes committed (run {run_id} recorded as dry_run).")
        else:
            cur.execute(
                "UPDATE metadata.etl_runs SET run_end_ts = now(), status = 'success' "
                "WHERE run_id = %s",
                (run_id,),
            )
            conn.commit()
            print(f"\nRun {run_id} committed successfully.")

    except Exception as exc:
        conn.rollback()
        reasons = explain_failure(exc)
        cur.execute(
            "UPDATE metadata.etl_runs "
            "SET run_end_ts = now(), status = 'failed', "
            "    notes = notes || ' | FAILED: ' || %s "
            "WHERE run_id = %s",
            (" ; ".join(reasons), run_id),
        )
        conn.commit()
        print(
            f"\nLOAD FAILED -- no data was changed (run {run_id} recorded as failed).\n"
            f"Reason(s):",
            file=sys.stderr,
        )
        for number, reason in enumerate(reasons, start=1):
            print(f"  {number}. {reason}", file=sys.stderr)
        print("Fix the cause at the source, then run again.", file=sys.stderr)
        if args.debug:
            raise
        sys.exit(1)

    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # only reached for a failure before the run record exists
        if "--debug" in sys.argv:
            raise
        print("\nLOAD FAILED before it started -- nothing was changed.\nReason(s):", file=sys.stderr)
        for number, reason in enumerate(explain_failure(exc), start=1):
            print(f"  {number}. {reason}", file=sys.stderr)
        sys.exit(1)
