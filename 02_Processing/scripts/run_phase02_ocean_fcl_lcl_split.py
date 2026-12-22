"""
File: run_phase02_ocean_fcl_lcl_split.py
Layer: 02_Processing / Phase 2, Store step (Ingest -> Store -> Act, ADR 009)
Responsibility: reads the latest Phase 1 ocean output, splits every row
                via split_fcl_lcl() (container_split.py), resolves
                container_code from core.container_type, and writes the
                result to two timestamped CSVs under phase2_output/ --
                Ocean-FCL-<run_datetime>.csv, Ocean-LCL-<run_datetime>.csv.

THIS SCRIPT ONLY WRITES FILES. It does not touch the database and never
will -- loading those files into fact.ocean_fcl_shipments /
fact.ocean_lcl_shipments is a deliberately SEPARATE script
(run_phase02_ocean_fcl_lcl_load.py), run explicitly and by hand after
reviewing this step's CSV output, so that there is never a combined
split-and-load step with no inspectable artifact in between.

INPUT (changed 2026-12-01): the newest Phase 1 ocean .xlsx, as Phase 1
writes it -- no manual CSV export in between. "Newest" is decided by the
run timestamp in the file name, so opening or re-saving an old file does
not make it the newest.

See container_split.py for the split rules and ADR 020 for how the
loader replaces a shipment across both tables.
"""

import sys

# Help first (SHWX-00107). Asking for help must not start a run, so this sits above every
# import that creates folders or log files. Importing this module from a test skips it.
if __name__ == "__main__":
    from script_help import handle_help
    handle_help("run_phase02_ocean_fcl_lcl_split.py", """\
run_phase02_ocean_fcl_lcl_split.py - Phase 2, ocean: split into FCL and LCL files

What it does  Takes the newest Phase 1 ocean workbook, splits every row into whole
              containers (FCL) and part containers (LCL), and resolves the container
              code. A shipment can appear in both files; that is valid.
Reads         02_Processing/phase1_output/Ocean-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx
              (the newest by the run time in the file name)
Writes        02_Processing/phase2_output/Ocean-FCL-<run date and time>.csv
              02_Processing/phase2_output/Ocean-LCL-<run date and time>.csv
Database      Never touched. It only writes files, so you can review them before a load.
Arguments     None. Start it with:
                  python3 run_phase02_ocean_fcl_lcl_split.py
Stops when    The newest Phase 1 file was saved before the newest Phase 0 file (run
              Phase 1 again), or a container type has no known container code.
Next step     Review the two CSV files, then rehearse the load:
                  python3 run_phase02_ocean_fcl_lcl_load.py --fcl-file <FCL csv> --lcl-file <LCL csv> --dry-run
""")

import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from container_split import UnknownContainerTypeError, split_fcl_lcl
from input_freshness import newest_saved, stop_if_older

PHASE0_OUTPUT_DIR = Path(__file__).resolve().parents[1] / "phase0_output"
PHASE1_OUTPUT_DIR = Path(__file__).resolve().parents[1] / "phase1_output"
PHASE2_OUTPUT_DIR = Path(__file__).resolve().parents[1] / "phase2_output"

# Phase 1 ocean output name: Ocean-<phase 0 date>-<run YYYY-MM-DD-HH-MM>.xlsx
PHASE1_OCEAN_NAME = re.compile(r"^Ocean-\d{8}-(\d{4}-\d{2}-\d{2}-\d{2}-\d{2})\.xlsx$")

# Sourced live from core.container_type -- see ADR 017. Hardcoded here
# deliberately (small, stable set) rather than queried on every
# run; if core.container_type's container_code values ever change, this
# map and CONTAINER_CBM_RANGES both need a matching update.
CONTAINER_CODE_MAP = {
    "22G0": 2220,
    "22R1": 2230,
    "25G0": 2500,
    "42G0": 4220,
    "42R1": 4432,
    "45G0": 4500,
    "45R1": 4532,
}

# Columns copied unchanged from the Phase 1 source row onto every output
# row -- everything except the two size/count columns and the
# container_type/container_code/shipment_volume fields split_fcl_lcl()
# decides per row. size_column is NOT written to output: it is only
# used internally to pick which source count to carry (see
# container_split.py's SplitRow docstring) -- size itself is derivable
# from container_type's first digit, so the fact tables carry it as a
# GENERATED STORED column instead of storing it twice.
CARRY_THROUGH_COLUMNS = [
    "cargo_id",
    "position_id",
    "job_type_id",
    "operations_group_code",
    "operations_branch_code",
    "account_manager_id",
    "support_manager_id",
    "mother_carrier_code",
    "mother_vessel_name",
    "mother_voyage_no",
    "shipment_key",
    "booking_date",
    "feeder_sail_date",
    "company_to_invoice_id",
    "shipper_id",
    "customer_id",
    "consignee_id",
    "load_port_agent_code",
    "discharge_port_agent_code",
    "feeder_load_port",
    "discharge_port",
    "final_destination",
    "status_code_id",
    "master_bl_no",
    "source_manifest_timestamp",
    "transshipment_port",
    "shipment_id",
]

# Carry-through columns that are really integer IDs, not measures.
# Any ID column with even one blank cell in the source file is read by
# pandas as float64 (to hold the NaN), which would print whole-number
# IDs as "83812.0" instead of "83812". Cast these back to pandas'
# nullable Int64 (capital I -- unlike numpy's int64, it can hold a NaN)
# before writing output.
INTEGER_ID_COLUMNS = [
    "cargo_id",
    "position_id",
    "job_type_id",
    "account_manager_id",
    "support_manager_id",
    "company_to_invoice_id",
    "shipper_id",
    "customer_id",
    "consignee_id",
    "status_code_id",
    "shipment_id",
    # container_code (from CONTAINER_CODE_MAP / ADR 017) is also an
    # integer, not a measure -- and the LCL file mixes real codes with
    # None (no-visibility rows), which forces the same float64 upcast
    # as the other IDs above.
    "container_code",
]


def find_latest_phase1_ocean_xlsx() -> Path:
    """
    Returns the Phase 1 ocean output with the newest run timestamp in its
    name. Files that do not match Phase 1's own naming pattern (copies,
    renamed files, Excel lock files) are ignored.
    """
    candidates = []
    for path in PHASE1_OUTPUT_DIR.glob("Ocean-*.xlsx"):
        match = PHASE1_OCEAN_NAME.match(path.name)
        if match:
            # The captured "YYYY-MM-DD-HH-MM" sorts correctly as text.
            candidates.append((match.group(1), path))
    if not candidates:
        raise FileNotFoundError(
            f"No Phase 1 ocean .xlsx found under {PHASE1_OUTPUT_DIR} -- "
            f"run run_phase01_ocean_obfuscation.py first."
        )
    return max(candidates)[1]


def split_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    fcl_rows: list[dict] = []
    lcl_rows: list[dict] = []
    unknown_types: set[str] = set()
    skipped: list[tuple[int, str]] = []

    for _, source_row in df.iterrows():
        shipment_id = int(source_row["shipment_id"])
        raw_container_type = source_row["container_type"]
        container_type = None if pd.isna(raw_container_type) else raw_container_type
        twenty_ft = float(source_row["20_ft_container"] or 0)
        forty_ft = float(source_row["40_ft_container"] or 0)

        try:
            splits = split_fcl_lcl(shipment_id, container_type, twenty_ft, forty_ft)
        except UnknownContainerTypeError as exc:
            unknown_types.add(container_type)
            skipped.append((shipment_id, str(exc)))
            continue

        for split in splits:
            out_row = {col: source_row[col] for col in CARRY_THROUGH_COLUMNS}
            out_row["container_type"] = split.container_type
            out_row["container_code"] = (
                CONTAINER_CODE_MAP.get(split.container_type)
                if split.container_type
                else None
            )
            out_row["container_count"] = split.count
            out_row["shipment_volume_cbm"] = split.shipment_volume

            (lcl_rows if split.is_lcl else fcl_rows).append(out_row)

    if unknown_types:
        # Hard-fail policy, matching container_split.py's own
        # UnknownContainerTypeError intent: an unmapped container_type
        # in production data is a signal CONTAINER_CODE_MAP/
        # CONTAINER_CBM_RANGES needs updating, not something to run
        # past silently.
        raise UnknownContainerTypeError(
            f"{len(skipped)} row(s) had an unmapped container_type: "
            f"{sorted(unknown_types)} -- update CONTAINER_CODE_MAP and "
            f"CONTAINER_CBM_RANGES before re-running. Affected "
            f"shipment_ids: {[s for s, _ in skipped]}"
        )

    fcl_df = pd.DataFrame(fcl_rows)
    lcl_df = pd.DataFrame(lcl_rows)

    for int_df in (fcl_df, lcl_df):
        for col in INTEGER_ID_COLUMNS:
            if col in int_df.columns:
                int_df[col] = int_df[col].astype("Int64")

    # FCL's container_count is a whole-container count BY DEFINITION --
    # split_fcl_lcl() only ever writes an FCL row from the integer part
    # of a source count (see its "whole >= 1" branch), so a fraction can
    # never reach this column. It prints as "1.0" instead of "1" purely
    # because Python's float(whole) + pandas' float64 default carried
    # through unchanged -- fix the dtype, not the (already-correct)
    # values. LCL's container_count is deliberately left as a float:
    # fractional shares (e.g. 0.33) are the entire reason that table
    # exists.
    if "container_count" in fcl_df.columns:
        fcl_df["container_count"] = fcl_df["container_count"].astype("Int64")

    return fcl_df, lcl_df


def main() -> None:
    source_path = find_latest_phase1_ocean_xlsx()
    # Stop when Phase 0 was run again after this Phase 1 file was written (SHWX-00107).
    stop_if_older(
        source_path, newest_saved(PHASE0_OUTPUT_DIR, "Ocean-*.xlsx"),
        what="The newest Phase 1 ocean file", newer_what="Newest Phase 0 ocean file",
        earlier_step="run_phase01_ocean_obfuscation.py",
    )
    print(f"Reading: {source_path}")

    df = pd.read_excel(source_path)
    fcl_df, lcl_df = split_dataframe(df)

    PHASE2_OUTPUT_DIR.mkdir(exist_ok=True)
    run_stamp = datetime.now().strftime("%Y-%m-%d-%H-%M")
    fcl_path = PHASE2_OUTPUT_DIR / f"Ocean-FCL-{run_stamp}.csv"
    lcl_path = PHASE2_OUTPUT_DIR / f"Ocean-LCL-{run_stamp}.csv"

    fcl_df.to_csv(fcl_path, index=False)
    lcl_df.to_csv(lcl_path, index=False)

    print(f"Source rows:        {len(df)}")
    print(f"FCL rows written:   {len(fcl_df)}  -> {fcl_path}")
    print(f"LCL rows written:   {len(lcl_df)}  -> {lcl_path}")
    print()
    print("Next step is manual: review these two files, then run")
    print("run_phase02_ocean_fcl_lcl_load.py with --fcl-file and --lcl-file")
    print("to load them into fact.ocean_fcl_shipments / fact.ocean_lcl_shipments.")


if __name__ == "__main__":
    main()
