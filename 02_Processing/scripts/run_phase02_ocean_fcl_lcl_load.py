"""
File: run_phase02_ocean_fcl_lcl_load.py
Layer: 02_Processing / Phase 2, Act step (Ingest -> Store -> Act, ADR 009)
Responsibility: loads one explicit phase2_output/ FCL/LCL CSV pair into
                fact.ocean_fcl_shipments / fact.ocean_lcl_shipments,
                using delete-then-insert per shipment_id (see the
                project's design draft, decision #9), guarded by:

  1. An ADR 016 shipment_id collision check (shipment_load_helpers.py,
     already built and tested against a scratch table -- this is where
     it gets wired into a real load for the first time). A collision
     (same shipment_id, DIFFERENT cargo_id/position_id) halts the
     ENTIRE run before a single row is touched -- never a partial
     write, matching the helper's own documented contract.
  2. A data-freshness safeguard on source_manifest_timestamp (design
     draft Section 8, ADR 021): refuses to load a file whose newest
     source_manifest_timestamp is from an EARLIER DAY than what's already
     loaded --
     the scenario this guards against is an accidentally stale re-run
     (e.g. after a delayed ERP export) silently overwriting fresher
     data that was already loaded. The check compares the INCOMING
     FILE's max timestamp against the CURRENT FLOOR, which is the
     greater of: MAX(source_manifest_timestamp) already in the target
     fact table, and MAX(file_datetime) from metadata.etl_files for
     this shipment_type's last successful load (the two-tier design --
     primary source is the fact table itself, metadata.etl_files is
     the backup/audit trail). The comparison is by calendar day: a file
     from the same day as the floor is allowed through whatever its time
     of day, as often as needed (e.g. a re-run after fixing an
     obfuscation-mapping gap). Only an earlier day is refused.

     Deliberately whole-file grained, not per-shipment_id: the concern
     this was asked to guard against is "the operator pointed the load
     script at an old snapshot by mistake", which this catches cleanly
     (an older snapshot's overall max can only be <= a newer one's, in
     a chronologically-consistent Type-1 pipeline). Per-shipment_id
     staleness tracking would add real complexity for a scenario that
     was never raised as a live concern -- not built here.

FCL and LCL load inside ONE transaction, and a shipment is replaced
across BOTH tables (ADR 020): every shipment_id present in either file
is deleted from both tables before the new rows are inserted. A shipment
can change load type between exports, and a mixed shipment (whole
containers plus a part container) legitimately has rows in both, so
neither table can be replaced on its own. All checks on both files run
before the first DELETE. Either everything commits or nothing does.

--dry-run runs the whole load, checks and writes included, inside the
transaction and rolls it back at the end (SHWX-00093). Its output lists the
rows that would be deleted and inserted. The run stays in metadata.etl_runs
with status 'dry_run'. A check that fails in a dry run fails the same way as
a real run and is recorded as 'failed'. The air loader works the same way.

THIS SCRIPT ONLY LOADS. It never picks a file for you -- both
--fcl-file and --lcl-file are required, explicit arguments (never a
"latest file" auto-pick, unlike the Store step) so a stale or wrong
file is never loaded by accident of glob ordering. Run explicitly and
separately, by hand, after reviewing the Store step's CSV output --
see run_phase02_ocean_fcl_lcl_split.py.

Requires: pip install psycopg2-binary python-dotenv (first added here
-- see test_shipment_load_safety.py for this project's only other
direct-psycopg2 usage, a throwaway test script). Credentials are read
from environment variables (via a local, gitignored .env file), never
hardcoded -- unlike test_shipment_load_safety.py's inline placeholder,
which was fine for a manual, one-off test but not for a script that
writes real production data.

Required environment variables (put these in a .env file next to this
script, or export them before running):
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

FCL_TABLE = "fact.ocean_fcl_shipments"
LCL_TABLE = "fact.ocean_lcl_shipments"

# Column order matches the executed DDL exactly (information_schema.columns,
# ordinal_position) minus the generated container_size column (Postgres
# computes it -- never write to it) and, for LCL, minus the identity
# lcl_shipment_id column (Postgres assigns it).
FCL_COLUMNS = [
    "cargo_id", "position_id", "job_type_id", "operations_group_code",
    "operations_branch_code", "account_manager_id", "support_manager_id",
    "mother_carrier_code", "mother_vessel_name", "mother_voyage_no",
    "shipment_key", "booking_date", "feeder_sail_date",
    "company_to_invoice_id", "shipper_id", "customer_id", "consignee_id",
    "load_port_agent_code", "discharge_port_agent_code", "feeder_load_port",
    "discharge_port", "final_destination", "status_code_id",
    "master_bl_no", "source_manifest_timestamp", "transshipment_port",
    "shipment_id", "container_type", "container_code", "container_count",
]

LCL_COLUMNS = FCL_COLUMNS + ["shipment_volume_cbm"]

# Explicit target type per column, keyed against the executed DDL --
# used to clean each cell right before it goes into an INSERT tuple.
# Needed because a plain CSV round-trip loses pandas' Int64 dtype: a
# column with even one blank cell anywhere in the file reads back as
# float64 (an integer ID prints as "16858.0", and a numpy.float64
# object at that), and pandas' NaN cannot be reliably swapped for a
# real Python None on a numeric column at the DataFrame level (a
# DataFrame-wide `.where(df.notnull(), None)` gets silently coerced
# back to NaN by float64 storage) -- so the cleaning has to happen per
# CELL, at insert time, not once over the whole DataFrame. `str` means
# "pass through as the object pandas already gave us" -- text columns
# survive the round-trip as plain Python str with no cleanup needed,
# and the three timestamp-shaped columns (booking_date, feeder_sail_date,
# source_manifest_timestamp) are left as their ISO-formatted strings
# for Postgres's own input parser to cast, not parsed here.
_INT = int
_FLOAT = float
_STR = str

FCL_COLUMN_TYPES = {
    "cargo_id": _INT, "position_id": _INT, "job_type_id": _INT,
    "operations_group_code": _STR, "operations_branch_code": _STR,
    "account_manager_id": _INT, "support_manager_id": _INT,
    "mother_carrier_code": _STR, "mother_vessel_name": _STR, "mother_voyage_no": _STR,
    "shipment_key": _STR, "booking_date": _STR, "feeder_sail_date": _STR,
    "company_to_invoice_id": _INT, "shipper_id": _INT, "customer_id": _INT,
    "consignee_id": _INT, "load_port_agent_code": _STR,
    "discharge_port_agent_code": _STR, "feeder_load_port": _INT,
    "discharge_port": _INT, "final_destination": _INT, "status_code_id": _INT,
    "master_bl_no": _STR, "source_manifest_timestamp": _STR,
    "transshipment_port": _INT, "shipment_id": _INT,
    "container_type": _STR, "container_code": _INT, "container_count": _INT,
}
LCL_COLUMN_TYPES = {
    **FCL_COLUMN_TYPES,
    "container_count": _FLOAT,       # fractional on LCL -- see design draft decision #10
    "shipment_volume_cbm": _FLOAT,
}


def clean_cell(value, caster):
    """
    Converts one pandas cell to a value psycopg2 can bind safely:
    real NaN/None -> Python None (a true SQL NULL, never the numeric
    NaN value); everything else -> the target column's native Python
    type, never a numpy scalar. See the column-type tables above for
    why this can't be done once over the whole DataFrame.
    """
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    return caster(value)


class StaleLoadError(RuntimeError):
    """Raised when the incoming file is older than what's already loaded."""


class CollisionError(RuntimeError):
    """Raised on an ADR 016 shipment_id collision -- see shipment_load_helpers.py."""


OCEAN_DESCRIPTION = """Load one Phase 2 ocean FCL/LCL CSV pair into fact.ocean_fcl_shipments and
fact.ocean_lcl_shipments.

Run it after run_phase02_ocean_fcl_lcl_split.py, once you have reviewed the two CSV
files. Every check on both files runs first. Then every shipment_id named in either
file is deleted from both tables and both files are inserted, in one transaction
(ADR 020). If anything fails, nothing is changed and the reasons are printed in
plain words.

The database login comes from DB_HOST, DB_PORT, DB_NAME, DB_USER and DB_PASSWORD
(environment variables or a local .env file)."""

OCEAN_EPILOG = """Example. Rehearse first; nothing is kept:
  python3 run_phase02_ocean_fcl_lcl_load.py \\
      --fcl-file ../phase2_output/Ocean-FCL-YYYY-MM-DD-HH-MM.csv \\
      --lcl-file ../phase2_output/Ocean-LCL-YYYY-MM-DD-HH-MM.csv --dry-run

Then the real load: the same command without --dry-run. It first asks whether you ran
the split, and only a y continues. Scripts and tests add --yes to skip the question.

Rules
  - Use the FCL and LCL file of the same split run (the same date and time in both names).
  - A file saved before the newest Phase 1 ocean file is refused: run the split again.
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
    """Refuse files that are not from one split run, or older than the newest Phase 1 file (SHWX-00107)."""
    from input_freshness import describe_if_older, describe_if_pair_differs, newest_saved

    problems = []
    pair = describe_if_pair_differs(args.fcl_file.name, args.lcl_file.name)
    if pair:
        problems.append(pair)
    newest_phase1 = newest_saved(Path(__file__).resolve().parents[1] / "phase1_output", "Ocean-*.xlsx")
    for path, label in ((args.fcl_file, "FCL file"), (args.lcl_file, "LCL file")):
        message = describe_if_older(
            path, newest_phase1, what=f"The {label}", newer_what="Newest Phase 1 ocean file",
            earlier_step="run_phase02_ocean_fcl_lcl_split.py",
        )
        if message:
            problems.append(message)
    if problems:
        print("\n\n".join(problems), file=sys.stderr)
        sys.exit(1)


def confirm_real_load(args: argparse.Namespace) -> None:
    """A real load asks once whether the split ran. A rehearsal never asks."""
    if args.dry_run:
        return
    from datetime import datetime

    def described(path: Path) -> str:
        if not path.exists():
            return f"{path.name}  (file not found yet)"
        return f"{path.name}  (saved {datetime.fromtimestamp(path.stat().st_mtime):%Y-%m-%d %H:%M})"

    confirm_or_exit([
        "",
        "This is a REAL load into the database, not a rehearsal.",
        f"  FCL file: {described(args.fcl_file)}",
        f"  LCL file: {described(args.lcl_file)}",
        "",
        "This script assumes both files were written together by",
        "run_phase02_ocean_fcl_lcl_split.py and that you reviewed them.",
        "Files from different split runs, or files that were never split, pollute the fact tables.",
        "",
        "Press y if you ran the split and reviewed both files.",
        "Press n (or Enter) to stop, then run the split first.",
    ], args.yes)


def parse_args() -> argparse.Namespace:
    parser = FriendlyParser(
        description=OCEAN_DESCRIPTION,
        epilog=OCEAN_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--fcl-file", required=True, type=Path,
        help="Path to the Ocean-FCL-*.csv file to load (explicit -- no auto-pick).",
    )
    parser.add_argument(
        "--lcl-file", required=True, type=Path,
        help="Path to the matching Ocean-LCL-*.csv file to load (explicit -- no auto-pick).",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Run every check, delete and insert inside the transaction, print "
             "what would change, then roll everything back. The run is recorded "
             "in metadata.etl_runs as 'dry_run'; no fact row and no "
             "metadata.etl_files row is kept (SHWX-00093).",
    )
    parser.add_argument(
        "--debug", action="store_true",
        help="After the readable failure report, also show the Python traceback.",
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
    return parse_or_show_help(parser)


def db_config_from_env() -> dict:
    load_dotenv()
    required = ["DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD"]
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError(
            f"Missing required environment variable(s): {', '.join(missing)}. "
            "Set them in a .env file next to this script, or export them "
            "before running. See this script's module docstring."
        )
    return dict(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", 5432)),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
    )


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"No such file: {path}")
    # No NaN/None cleanup here -- deliberately. It has to happen per
    # cell, at insert-tuple-building time, using each column's known
    # target type (clean_cell(), above) -- see FCL_COLUMN_TYPES'
    # comment for why a DataFrame-wide cleanup silently fails on
    # genuinely numeric columns.
    return pd.read_csv(path)


def check_freshness(cur, table: str, shipment_type: str, incoming_max_ts) -> None:
    """
    Raises StaleLoadError if incoming_max_ts is from an earlier calendar
    day than the current floor. Same-day loads and re-runs are always
    allowed, whatever their time of day (ADR 021). See this module's docstring for the two-tier design.
    """
    cur.execute(f"SELECT MAX(source_manifest_timestamp) FROM {table}")
    (primary_floor,) = cur.fetchone()

    cur.execute(
        "SELECT MAX(file_datetime) FROM metadata.etl_files "
        "WHERE shipment_type = %s AND status = 'success'",
        (shipment_type,),
    )
    (secondary_floor,) = cur.fetchone()

    candidates = [ts for ts in (primary_floor, secondary_floor) if ts is not None]
    floor = max(candidates) if candidates else None

    if floor is not None and incoming_max_ts.date() < floor.date():
        raise StaleLoadError(
            f"Refusing to load into {table}: incoming file's newest "
            f"source_manifest_timestamp ({incoming_max_ts}) is from an earlier day than "
            f"the current floor ({floor}). This file looks stale relative "
            f"to what's already loaded -- if that's genuinely expected "
            f"(e.g. reloading a deliberately older snapshot), that needs "
            f"a human decision, not this script overriding the safeguard."
        )


def check_collisions(cur, frames: list[pd.DataFrame]) -> None:
    """
    Raises CollisionError if any incoming shipment_id stands for more than
    one (cargo_id, position_id) -- either within the two incoming files, or
    between a file and a row already stored in EITHER fact table. Runs
    before any write, per ADR 016's "hard stop, do not write" contract.

    Both tables are checked for every id, not just the table the row is
    headed for: the replace step deletes the id from both, so a collision
    hiding in the other table would otherwise be deleted silently.
    """
    identity = ["shipment_id", "cargo_id", "position_id"]
    incoming = pd.concat([df[identity] for df in frames]).drop_duplicates().astype(int)

    clashing = incoming[incoming.duplicated(subset=["shipment_id"], keep=False)]
    if not clashing.empty:
        raise CollisionError(
            "ADR 016 shipment_id collision inside the incoming files: one "
            "shipment_id with different (cargo_id, position_id) pairs:\n"
            f"{clashing.sort_values(identity).to_string(index=False)}"
        )

    for shipment_id, cargo_id, position_id in incoming.itertuples(index=False):
        for table in (FCL_TABLE, LCL_TABLE):
            decision = check_shipment_load_safety(
                cur, table, int(shipment_id), int(cargo_id), int(position_id)
            )
            if decision == LoadDecision.COLLISION:
                raise CollisionError(
                    f"ADR 016 shipment_id collision in {table}: shipment_id "
                    f"{shipment_id} already exists with a DIFFERENT "
                    f"(cargo_id, position_id) than the incoming "
                    f"({cargo_id}, {position_id}). Halting -- this needs human "
                    f"investigation (see ADR 016's Collision resolution "
                    f"mechanism), never an automatic overwrite."
                )


def load_pair(cur, fcl_path: Path, lcl_path: Path, run_id: int, dry_run: bool = False) -> None:
    """
    Loads one FCL/LCL file pair, replacing each shipment across both
    tables (ADR 020). The order matters: every check first, then every
    delete, then every insert. The caller owns the transaction, and rolls
    it back after a dry run. dry_run only changes the wording of the report.
    """
    targets = [
        (fcl_path, FCL_TABLE, FCL_COLUMNS, FCL_COLUMN_TYPES, "ocean_fcl"),
        (lcl_path, LCL_TABLE, LCL_COLUMNS, LCL_COLUMN_TYPES, "ocean_lcl"),
    ]
    full_frames = [read_csv(path) for path, *_ in targets]

    # 0. Rows without a shipment_key are not loaded: they cannot be matched to a
    #    stored shipment (ADR 020, section 7). They are listed, never silent.
    frames, no_key_ids = [], set()
    for df, (path, *_rest) in zip(full_frames, targets):
        kept, dropped, notice = drop_rows_without_key(df, path.name)
        frames.append(kept)
        no_key_ids |= {int(i) for i in dropped["shipment_id"]}
        if notice:
            print(notice)
    no_key_ids -= {int(i) for df in frames for i in df["shipment_id"]}

    # 1. Checks -- nothing has been written yet.
    max_timestamps = []
    for df, (_, table, _, _, shipment_type) in zip(full_frames, targets):
        incoming_max_ts = pd.to_datetime(df["source_manifest_timestamp"]).max()
        check_freshness(cur, table, shipment_type, incoming_max_ts)
        max_timestamps.append(incoming_max_ts)
    check_collisions(cur, frames)

    # Data problems the database would otherwise report one at a time, as a
    # Python error: collect them all, in plain words, before anything is written.
    problems = []
    for df, (_, table, columns, _, _) in zip(frames, targets):
        problems += find_data_problems(cur, table, df, columns)

    # A stored shipment with no match in the new files stops the load, in a dry
    # run exactly as in a real one (ADR 020, section 7).
    unmatched, replaced_ids = find_unmatched_stored(cur, [t[1] for t in targets], frames, no_key_ids)
    problems += unmatched
    if problems:
        raise LoadRefused(problems)

    # 2. Delete the union of both files' shipment_ids from both tables, plus the
    #    stored shipments that a new shipment replaces under a new position number.
    shipment_ids = sorted(
        {int(i) for df in frames for i in df["shipment_id"].unique()} | set(replaced_ids)
    )
    deleted = {}
    for _, table, *_ in targets:
        cur.execute(f"DELETE FROM {table} WHERE shipment_id = ANY(%s)", (shipment_ids,))
        deleted[table] = cur.rowcount

    # 3. Insert each file into its own table.
    for df, incoming_max_ts, (path, table, columns, column_types, shipment_type) in zip(
        frames, max_timestamps, targets
    ):
        rows = [
            tuple(clean_cell(row[col], column_types[col]) for col in columns)
            for _, row in df.iterrows()
        ]
        col_list = ", ".join(columns)
        if rows:
            execute_values(cur, f"INSERT INTO {table} ({col_list}) VALUES %s", rows)

        cur.execute(
            "INSERT INTO metadata.etl_files "
            "(run_id, file_name, file_datetime, shipment_type, status, row_count, processed_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, now())",
            (run_id, path.name, incoming_max_ts, shipment_type, "success", len(df)),
        )

        verbs = ("would delete", "would insert") if dry_run else ("deleted", "inserted")
        not_loaded = len(full_frames[0 if table == FCL_TABLE else 1]) - len(df)
        print(
            f"{table}: {verbs[0]} {deleted[table]} existing row(s) for "
            f"{len(shipment_ids)} shipment_id(s) across both files, "
            f"{verbs[1]} {len(rows)} row(s) from {path.name}"
            + (f" ({not_loaded} row(s) without a shipment_key not loaded)" if not_loaded else "")
            + "."
        )


def main() -> None:
    args = parse_args()
    stop_if_inputs_are_out_of_date(args)
    db_config = db_config_from_env()
    confirm_real_load(args)

    conn = psycopg2.connect(**db_config)
    conn.autocommit = False
    cur = conn.cursor()

    # The run row is inserted and committed FIRST, on its own, before any
    # loading starts -- so run_id is durable even if everything after
    # this fails. A rollback later undoes the FCL/LCL DELETE/INSERT and
    # this run's metadata.etl_files rows, but never this etl_runs row:
    # metadata.etl_runs exists to answer "what happened", including "it
    # failed and here's why", so a failed run must leave a record, not
    # vanish along with the data changes it attempted.
    cur.execute(
        "INSERT INTO metadata.etl_runs (initiated_by, notes) VALUES (%s, %s) "
        "RETURNING run_id",
        (
            args.initiated_by,
            f"FCL={args.fcl_file.name}, LCL={args.lcl_file.name}"
            + (" [DRY RUN]" if args.dry_run else ""),
        ),
    )
    (run_id,) = cur.fetchone()
    conn.commit()

    try:
        load_pair(cur, args.fcl_file, args.lcl_file, run_id, dry_run=args.dry_run)

        if args.dry_run:
            # Same shape as the air loader: everything ran, so every check
            # passed. Undo the DELETE/INSERT and the etl_files rows, keep
            # the run record, and mark it as a dry run.
            conn.rollback()
            cur.execute(
                "UPDATE metadata.etl_runs SET run_end_ts = now(), status = 'dry_run' "
                "WHERE run_id = %s",
                (run_id,),
            )
            conn.commit()
            print(
                f"\nDRY RUN -- all checks passed, no data changes committed "
                f"(run {run_id} recorded as dry_run)."
            )
        else:
            cur.execute(
                "UPDATE metadata.etl_runs SET run_end_ts = now(), status = 'success' "
                "WHERE run_id = %s",
                (run_id,),
            )
            conn.commit()
            print(f"\nRun {run_id} committed successfully.")

    except Exception as exc:
        conn.rollback()  # undoes the FCL/LCL DELETE/INSERT and this run's etl_files rows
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
