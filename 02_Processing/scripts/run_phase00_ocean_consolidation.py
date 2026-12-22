"""
File: run_phase00_ocean_consolidation.py
Layer: 02_Processing / Runner
Responsibility: Phase 0 — sweep every ocean source file, run it through the
                existing FileTransformEngine + DataAggregatorAndDeduplicator
                pipeline, and write ONE flat, consolidated Excel workbook.

WHAT THIS SCRIPT DOES NOT DO
------------------------------
It does not write to a database. It does not touch processed_ocean.txt
(that incremental "already ingested" tracking belongs to a different,
daily-ingestion runner, not part of this project's current script set).
Phase 0 is a full, repeatable consolidation of everything currently sitting
in 06_Datasets/Source Files/ocean — not an incremental daily append.
Running this script twice in a row simply regenerates the same flat file
from the same source files.

Zero new business logic lives here. Parsing, header stitching, alias
mapping, schema validation, type enforcement, deduplication, and business
filters are ALL handled by transform_engine.py / data_aggregator.py /
folder_sweeper.py. This script only:
  1. Sweeps 06_Datasets/Source Files/ocean
  2. Assembles + dedupes + filters
  3. Appends one empty placeholder column: office_code
     (populated later, by the Phase 1 obfuscation step — NOT here)
  4. Writes the result to one flat .xlsx file in 06_Datasets/

WHY office_code IS EMPTY HERE
--------------------------------
Obfuscation (Phase 1) is what decides the office_code value per row. Phase 0
only reserves the column so the workbook Phase 1 receives already has the
right shape — no column-insert step needed downstream.

OUTPUT
------
06_Datasets/Ocean-YYYYMMDD.xlsx
    One sheet, named after config.SEA_TABLE, containing every EXPECTED_COLUMNS
    column + Source_Manifest_File + Source_Manifest_Timestamp +
    BI_Operation_Group_Code + office_code (empty).
    YYYYMMDD is this run's date — re-running the same day overwrites the
    same file; running on a later date produces a new dated file.
"""

import sys

# Help first (SHWX-00107). Asking for help must not start a run, so this sits above every
# import that creates folders or log files. Importing this module from a test skips it.
if __name__ == "__main__":
    from script_help import handle_help
    handle_help("run_phase00_ocean_consolidation.py", """\
run_phase00_ocean_consolidation.py - Phase 0, ocean: consolidate the raw ERP exports

What it does  Sweeps every ocean export in the incoming folder, rebuilds the two-row
              headers, checks the columns, removes duplicates (the newest file wins
              for a repeated cargo number), applies the business filters and writes
              one flat workbook. It is a full sweep every time, not a daily append.
Reads         01_Ingestion/Raw/ocean/incoming/  (.xls and .xlsx exports)
Writes        02_Processing/phase0_output/Ocean-YYYYMMDD.xlsx
              (a second run on the same day overwrites it)
              02_Processing/logs/  (run log, and pipeline-error-log.csv for warnings)
Database      Not used.
Arguments     None. Start it with:
                  python3 run_phase00_ocean_consolidation.py
Stops when    A source file has missing or unexpected columns, or a positive container
              count has no container type (ADR 019). The log names the reason.
Next step     python3 run_phase01_ocean_obfuscation.py
""")

import sys
from pathlib import Path
from datetime import datetime

import pandas as pd

from config import (
    LOGGER_NAME,
    SOURCE_OCEAN,
    LOG_DIR,
    PHASE0_OUTPUT_DIR,
    PHASE0_OCEAN_FILE_PREFIX,
    OFFICE_CODE_COLUMN,
    SEA_TABLE,
    CONTAINER_20FT_COLUMN,
    CONTAINER_40FT_COLUMN,
    CONTAINER_TYPE_COLUMN,
    DEBUG_ROW_ID_COLUMN,
)


def ensure_directories() -> None:
    """
    Creates every directory this script touches, if missing.
    Must run before configure_logging() so logs/ exists when the log
    file handler tries to create pipeline-ocean-phase0-*.log.
    Uses print() here (not log) because the logger is not set up yet.
    """
    for label, path in {
        "logs":                       LOG_DIR,
        "06_Datasets/Source Files/ocean": SOURCE_OCEAN,
        "06_Datasets (Phase 0 output)":    PHASE0_OUTPUT_DIR,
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
configure_logging(RUN_START, mode="ocean-phase0")

import logging
log = logging.getLogger(LOGGER_NAME)

from data_aggregator import DataAggregatorAndDeduplicator
from folder_sweeper import FolderSweeper
from transform_engine import PipelineValidationError
from container_type_gate import enforce_container_type_present

def harvest_manifest_errors(staged_manifest: list) -> None:
    """
    Walks the sweep manifest and records every file-level error into the
    structured error log (error_log.csv). Classification logic kept in sync
    by hand with any other runner that does the same thing — duplicated
    rather than imported because this script owns its own
    ensure_directories()/configure_logging() call order.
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
    Phase 1 (obfuscation) populates it — not this script.
    """
    df[OFFICE_CODE_COLUMN] = ""
    return df


def check_container_type_warnings(df: pd.DataFrame) -> list[str]:
    """
    Surfaces ONE non-fatal data-quality condition on KONTEYNER TIPI/
    20 KONTEYNER ADEDI/40 KONTEYNER ADEDI, confirmed by Tolga
    2026-09-16. This function only warns; the hard stop is
    container_type_gate.py (ADR 019). Duplicated in
    run_phase01_ocean_obfuscation.py -- matching write_flat_excel()'s
    existing per-runner duplication rather than a new shared module.

    A positive container count (20ft or 40ft) with a null
    container_type -- a shipment that should have a type but doesn't.

    A SECOND condition previously checked here (no container count at
    all, with a non-null container_type) was REMOVED entirely 2026-09-16
    -- Tolga confirmed with the business this is a legitimate case, not
    invalid data, and apply_container_type_obfuscation() now imputes a
    real count for it rather than leaving it flagged.

    REVISED 2026-09-24: no longer logs directly via log.warning() at the
    point of detection -- confirmed easy to miss, buried near the top of
    a long run log. Instead RETURNS a list of human-readable warning
    message strings (empty if no issue found); the caller collects this
    and logs it as a single END-OF-RUN SUMMARY BLOCK, immediately before
    the final "RUN COMPLETE" banner, so it's genuinely visible without
    scrolling back through the full log. Each message is enriched with
    the affected rows' raw DEBUG_ROW_ID_COLUMN (YUK NO) values, matching
    the same enrichment already applied to hard-fail errors
    (_enrich_unmapped_with_row_id() in obfuscation_engine.py) for the
    same reason -- a bare row count alone isn't something a human can
    go trace back to a specific shipment.

    record_error() is STILL called immediately here, not deferred to
    the end -- pipeline-error-log.csv is a separate, persistent audit
    trail, not the console/run-log output this revision addresses.

    Ocean-only -- see config.py's CONTAINER TYPE section. Not called
    from the air runner.
    """
    from pipeline_logger import record_error

    twenty = pd.to_numeric(df[CONTAINER_20FT_COLUMN], errors="coerce").fillna(0)
    forty = pd.to_numeric(df[CONTAINER_40FT_COLUMN], errors="coerce").fillna(0)
    container_type = df[CONTAINER_TYPE_COLUMN]

    # An empty cell is "" here, not NaN, until the workbook is written.
    missing = container_type.fillna("").astype(str).str.strip() == ""
    condition_a = ((twenty > 0) | (forty > 0)) & missing

    warnings: list[str] = []
    if condition_a.any():
        count = int(condition_a.sum())
        row_ids = sorted(df.loc[condition_a, DEBUG_ROW_ID_COLUMN].dropna().unique().tolist())
        message = (
            f"Container-type data quality: {count} row(s) have a container "
            f"count > 0 but no {CONTAINER_TYPE_COLUMN} "
            f"({DEBUG_ROW_ID_COLUMN}: {row_ids})."
        )
        warnings.append(message)
        record_error(
            "Pipeline",
            "Data Quality Warning",
            f"{count} row(s): container count present, {CONTAINER_TYPE_COLUMN} missing "
            f"({DEBUG_ROW_ID_COLUMN}: {row_ids})",
        )

    return warnings


def write_flat_excel(df: pd.DataFrame, output_dir: Path, prefix: str, run_start: datetime) -> Path:
    """
    Writes df to one flat .xlsx sheet: {prefix}-{YYYYMMDD}.xlsx in output_dir.
    Sheet name matches config.SEA_TABLE — the dataset's logical name.
    Returns the path written.
    """
    out_path = output_dir / f"{prefix}-{run_start:%Y%m%d}.xlsx"
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=SEA_TABLE, index=False)
    return out_path


if __name__ == "__main__":

    exit_code   = 0
    rows_written = 0
    collected_warnings: list[str] = []

    log.info("=" * 60)
    log.info(f"SHIPPINGWORX PHASE 0 — OCEAN CONSOLIDATION  {RUN_START.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"Source : {SOURCE_OCEAN}")
    log.info(f"Output : {PHASE0_OUTPUT_DIR}")
    log.info("=" * 60)

    try:
        # 1. Sweep and stage EVERY file currently in the ocean source folder.
        #    No processed-log filtering — Phase 0 is a full, repeatable
        #    consolidation, not an incremental append.
        staged_manifest = FolderSweeper.sweep_and_stage(str(SOURCE_OCEAN))

        log_run_started(len(staged_manifest))

        if not staged_manifest:
            log.warning(
                f"Runner -> No .xls/.xlsx files found in '{SOURCE_OCEAN}'. "
                f"Nothing to consolidate."
            )
        else:
            # 2. Record any file-level errors into the structured error log.
            harvest_manifest_errors(staged_manifest)

            # 3. Assemble, deduplicate, apply business filters, enforce types.
            #    Identical call to the one run_data_aggregator.py makes —
            #    same schema, same dedup key, same business rules.
            final_df = DataAggregatorAndDeduplicator.assemble_and_finalize(staged_manifest)

            # 3b. Surface (never hard-fail on) container-type/count
            #     data-quality conditions -- confirmed 2026-09-16.
            #     Collected, not logged immediately -- see
            #     check_container_type_warnings()'s own docstring.
            collected_warnings.extend(check_container_type_warnings(final_df))

            # 3c. Hard stop on the same condition for any shipment that is
            #     not a known exception (ADR 019). Before the output write.
            enforce_container_type_present(final_df)

            # 4. Reserve the office_code column for Phase 1. Empty here.
            final_df = add_office_code_placeholder(final_df)

            # 5. Write the flat, consolidated Excel workbook.
            out_path = write_flat_excel(final_df, PHASE0_OUTPUT_DIR, PHASE0_OCEAN_FILE_PREFIX, RUN_START)
            rows_written = len(final_df)

            log.info(f"Runner -> {rows_written} row(s) written to '{out_path}'.")
            print(f"\nPhase 0 complete: {rows_written} row(s) -> {out_path}\n")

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

        log.critical(f"PIPELINE STOPPED — SCHEMA VALIDATION FAILURE\n{schema_err}")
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

        # END-OF-RUN WARNING SUMMARY (added 2026-09-24) -- logged here,
        # immediately before the final banner, so every collected
        # non-hard-fail warning is genuinely visible without scrolling
        # back through the full run log. A hard-fail needs no equivalent
        # here -- it already stops the pipeline immediately via its own
        # CRITICAL log line, so nothing runs after it to defer.
        if collected_warnings:
            log.info("-" * 60)
            log.info(f"WARNING SUMMARY -- {len(collected_warnings)} item(s):")
            for warning_msg in collected_warnings:
                log.warning(f"  {warning_msg}")
            log.info("-" * 60)

        log.info("=" * 60)
        log.info(
            f"PHASE 0 — RUN {'COMPLETE' if success else 'FAILED'}  "
            f"{elapsed:.1f}s  |  {rows_written} rows  |  {error_count} error(s)"
        )
        log.info("=" * 60)

        close_logging(run_end)

    sys.exit(exit_code)
