"""
File: run_phase00_air_consolidation.py
Layer: 02_Processing / Runner
Responsibility: Phase 0 - sweep every air (Hava) source file, run it through
                AirFileTransformEngine + DataAggregatorAndDeduplicator, and
                write ONE flat, consolidated Excel workbook.

This is the air equivalent of run_phase00_ocean_consolidation.py. Only the
differences are called out below - everything else is identical in
structure and intent:

  - Sweeps SOURCE_AIR instead of SOURCE_OCEAN
  - Passes engine_class=AirFileTransformEngine to FolderSweeper.sweep_and_stage()
    (air files: single header row at row 0, DD/MM/YYYY dates, no ocean-style
    multi-row title stitching - all handled inside AirFileTransformEngine,
    not here)
  - Passes AIR_EXPECTED_COLUMNS / AIR_INTEGER_COLS / AIR_DATE_COLS /
    AIR_FLOAT_COLS / AIR_DEDUP_KEY ("YUK NO") to assemble_and_finalize()
  - Output file uses PHASE0_AIR_FILE_PREFIX ("Air") instead
    of the ocean prefix, and the sheet is named AIR_TABLE

WHAT THIS SCRIPT DOES NOT DO
------------------------------
Same as ocean: no database write, no processed-file log, full resweep of
every file in the source folder on every run rather than an incremental
daily append. Appends the same empty office_code placeholder column,
populated later by Phase 1 obfuscation - not here.

TESTED 2026-07-17
------------------
Verified in a sandbox against two synthetic air files before deployment:
  - Cross-file override: same MAWB NO in an older and a newer file ->
    newer file's row correctly wins.
  - Intra-file duplicate guard (added to data_aggregator.py the same day):
    a MAWB NO repeated twice within one file correctly logged a WARNING
    and resolved to one row without crashing.
  - Day-first date parsing ("21/04/2026" -> 2026-04-21, not misread as
    month 21).
  - Header correctly found at row 0 with no ocean-style title-row
    stitching.
  - office_code column present, empty, last column.
Subsequently verified against the real air source folder on 2026-07-17 -
see the ASSUMPTION note below.

ASSUMPTION FLAGGED FOR VERIFICATION - RESOLVED 2026-07-17
--------------------------------------
extract_file_datetime() (shared with the ocean runner, defined once in
data_aggregator.py) parses DDMMYYYYHHMM_suffix from the filename stem -
e.g. "01062026_0705_bea9f_MES.xlsx" -> 2026-06-01 07:05. This assumed air
filenames follow the same naming convention as ocean, just with an
additional fixed "_MES" suffix after the random hex tag. CONFIRMED against
the real air source folder on 2026-07-17: all 41 real files matched this
pattern and parsed correctly with zero PipelineValidationError instances.

OUTPUT
------
06_Datasets/Air-YYYYMMDD.xlsx
    One sheet, named after config.AIR_TABLE, containing every
    AIR_EXPECTED_COLUMNS column + Source_Manifest_File +
    Source_Manifest_Timestamp + BI_Operation_Group_Code + office_code (empty).
"""

import sys

# Help first (SHWX-00107). Asking for help must not start a run, so this sits above every
# import that creates folders or log files. Importing this module from a test skips it.
if __name__ == "__main__":
    from script_help import handle_help
    handle_help("run_phase00_air_consolidation.py", """\
run_phase00_air_consolidation.py - Phase 0, air: consolidate the raw ERP exports

What it does  Sweeps every air export in the incoming folder, checks the columns,
              removes duplicates (the newest file wins for a repeated shipment),
              applies the business filters and writes one flat workbook. It is a
              full sweep every time, not a daily append.
Reads         01_Ingestion/Raw/air/incoming/  (.xls and .xlsx exports)
Writes        02_Processing/phase0_output/Air-YYYYMMDD.xlsx
              (a second run on the same day overwrites it)
              02_Processing/logs/  (run log, and pipeline-error-log.csv for warnings)
Database      Not used.
Arguments     None. Start it with:
                  python3 run_phase00_air_consolidation.py
Stops when    A source file has missing or unexpected columns. The log names the reason.
Next step     python3 run_phase01_air_obfuscation.py
""")

import sys
from pathlib import Path
from datetime import datetime

import pandas as pd

from config import (
    LOGGER_NAME,
    SOURCE_AIR,
    LOG_DIR,
    PHASE0_OUTPUT_DIR,
    PHASE0_AIR_FILE_PREFIX,
    OFFICE_CODE_COLUMN,
    AIR_TABLE,
    AIR_EXPECTED_COLUMNS,
    AIR_INTEGER_COLS,
    AIR_DATE_COLS,
    AIR_FLOAT_COLS,
    AIR_DEDUP_KEY,
)


def ensure_directories() -> None:
    """
    Creates every directory this script touches, if missing.
    Must run before configure_logging() so logs/ exists when the log
    file handler tries to create pipeline-air-phase0-*.log.
    Uses print() here (not log) because the logger is not set up yet.
    """
    for label, path in {
        "logs":                         LOG_DIR,
        "06_Datasets/Source Files/air": SOURCE_AIR,
        "06_Datasets (Phase 0 output)":  PHASE0_OUTPUT_DIR,
    }.items():
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)
            print(f"[setup] Created directory: {path}")


RUN_START = datetime.now()
ensure_directories()

from pipeline_logger import (
    configure_logging,
    close_logging,
    flush_error_log,
    log_run_started,
    log_run_completed,
)
configure_logging(RUN_START, mode="air-phase0")

import logging
log = logging.getLogger(LOGGER_NAME)

from data_aggregator import DataAggregatorAndDeduplicator
from folder_sweeper import FolderSweeper
from transform_engine import PipelineValidationError
from transform_engine_air import AirFileTransformEngine


def harvest_manifest_errors(staged_manifest: list) -> None:
    """
    Walks the sweep manifest and records every file-level error into the
    structured error log (error_log.csv). Identical classification logic
    to the ocean runner - kept in sync by hand, same rationale documented
    there.
    """
    from pipeline_logger import record_error
    for record in staged_manifest:
        if not record["HasError"]:
            continue
        fname   = record["FileName"]
        raw_msg = record["ErrorMessage"]
        if "PipelineValidation" in raw_msg or "Schema" in raw_msg or "Data Type Error" in raw_msg:
            reason = "Schema Validation"
        elif "cannot open" in raw_msg.lower() or "no such file" in raw_msg.lower():
            reason = "File Read Error"
        else:
            reason = "Unexpected Error"
        record_error(fname, reason, raw_msg.split("\n")[0])


def add_office_code_placeholder(df: pd.DataFrame) -> pd.DataFrame:
    """
    Appends OFFICE_CODE_COLUMN ("office_code") as the last column, empty.
    Phase 1 (obfuscation) populates it - not this script.
    """
    df[OFFICE_CODE_COLUMN] = ""
    return df


def write_flat_excel(df: pd.DataFrame, output_dir: Path, prefix: str, run_start: datetime) -> Path:
    """
    Writes df to one flat .xlsx sheet: {prefix}-{YYYYMMDD}.xlsx in output_dir.
    Sheet name matches config.AIR_TABLE.
    Returns the path written.
    """
    out_path = output_dir / f"{prefix}-{run_start:%Y%m%d}.xlsx"
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=AIR_TABLE, index=False)
    return out_path


if __name__ == "__main__":

    exit_code    = 0
    rows_written = 0

    log.info("=" * 60)
    log.info(f"SHIPPINGWORX PHASE 0 - AIR CONSOLIDATION  {RUN_START.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"Source : {SOURCE_AIR}")
    log.info(f"Output : {PHASE0_OUTPUT_DIR}")
    log.info("=" * 60)

    try:
        # 1. Sweep and stage EVERY file currently in the air source folder.
        #    engine_class=AirFileTransformEngine - this is the only line
        #    that tells the shared FolderSweeper to use air parsing rules
        #    instead of ocean's.
        staged_manifest = FolderSweeper.sweep_and_stage(
            str(SOURCE_AIR),
            engine_class=AirFileTransformEngine,
        )

        log_run_started(len(staged_manifest))

        if not staged_manifest:
            log.warning(
                f"Runner -> No .xls/.xlsx files found in '{SOURCE_AIR}'. "
                f"Nothing to consolidate."
            )
        else:
            # 2. Record any file-level errors into the structured error log.
            harvest_manifest_errors(staged_manifest)

            # 3. Assemble, deduplicate (by booking year + YUK NO), apply business filters,
            #    enforce types - using the AIR_* schema constants.
            final_df = DataAggregatorAndDeduplicator.assemble_and_finalize(
                staged_manifest,
                expected_columns = AIR_EXPECTED_COLUMNS,
                integer_cols     = AIR_INTEGER_COLS,
                date_cols        = AIR_DATE_COLS,
                float_cols       = AIR_FLOAT_COLS,
                dedup_key        = AIR_DEDUP_KEY,
            )

            # 4. Reserve the office_code column for Phase 1. Empty here.
            final_df = add_office_code_placeholder(final_df)

            # 5. Write the flat, consolidated Excel workbook.
            out_path = write_flat_excel(final_df, PHASE0_OUTPUT_DIR, PHASE0_AIR_FILE_PREFIX, RUN_START)
            rows_written = len(final_df)

            log.info(f"Runner -> {rows_written} row(s) written to '{out_path}'.")
            print(f"\nPhase 0 (air) complete: {rows_written} row(s) -> {out_path}\n")

    except PipelineValidationError as schema_err:
        from pipeline_logger import record_error
        fname       = getattr(schema_err, "filename", "Unknown")
        unexpected  = getattr(schema_err, "unexpected_cols", [])
        missing_req = getattr(schema_err, "missing_required_cols", [])

        if unexpected:
            record_error(fname, "Schema Validation", f"Unexpected columns: {unexpected}")
        if missing_req:
            record_error(fname, "Schema Validation", f"Missing REQUIRED columns: {missing_req}")
        if not unexpected and not missing_req:
            record_error(fname, "Schema Validation", str(schema_err).split("\n")[0])

        log.critical(f"PIPELINE STOPPED - SCHEMA VALIDATION FAILURE\n{schema_err}")
        exit_code = 1

    except Exception as fatal_err:
        from pipeline_logger import record_error
        record_error("Pipeline", "Fatal Error", str(fatal_err).split("\n")[0])
        log.critical(f"FATAL: {fatal_err}", exc_info=True)
        exit_code = 1

    finally:
        run_end = datetime.now()
        elapsed = (run_end - RUN_START).total_seconds()
        success = (exit_code == 0)

        error_count = flush_error_log()

        log_run_completed(
            success=success,
            rows_written=rows_written,
            error_count=error_count,
            elapsed_seconds=elapsed,
        )

        log.info("=" * 60)
        log.info(
            f"PHASE 0 (AIR) - RUN {'COMPLETE' if success else 'FAILED'}  "
            f"{elapsed:.1f}s  |  {rows_written} rows  |  {error_count} error(s)"
        )
        log.info("=" * 60)

        close_logging(run_end)

    sys.exit(exit_code)
