"""
File: run_phase01_ocean_obfuscation.py
Layer: 02_Processing / Runner
Responsibility: Phase 1 -- read the most recent Phase 0 Ocean workbook,
                run every registered step from obfuscation_engine.py, and
                write one flat, obfuscated Excel workbook.

WHAT THIS SCRIPT DOES NOT DO
------------------------------
It does not touch Air. Air's own equivalent, run_phase01_air_obfuscation.py,
imports many of the same obfuscation_engine.py functions where the raw
column name and mechanism are identical (vendor, customer, staff,
operations_branch, job_type, status, sefer_no) -- see that runner's own
docstring for the full list of what's shared vs. Air-specific.

Zero business logic lives here. Conversion table loading, column mapping,
and per-column replacement are ALL handled by obfuscation_engine.py. This
script only:
  1. Finds the most recent Phase 0 Ocean file in PHASE0_OUTPUT_DIR.
  2. Runs every step in obfuscation_engine.OBFUSCATION_STEPS, in order.
  3. Writes the result to PHASE1_OUTPUT_DIR, filename = input filename
     with the run's start time appended (2026-08-03: changed from
     same-filename-overwrites-previous-run, so every run is individually
     trackable -- see write_flat_excel() below).
  4. Logs replaced counts per step. If any value in a target column has
     no entry in that step's conversion table, obfuscation_engine.py
     raises ObfuscationValidationError -- this runner records the exact
     column(s)/value(s) to pipeline-error-log.csv and stops the run with
     a non-zero exit code (HARD FAIL, 2026-07-20). A partially obfuscated
     file must never be written; see obfuscation_engine.py's module
     docstring for the full rationale.

SUPERSEDES: 99_Archive/02_Processing/obfuscation/Final_Data_Obfuscation-OfficeScript.ts
Retired 2026-07-20 -- prefix/substring matching against a hardcoded dict,
run manually inside Excel. This runner does exact-match against
config.VENDOR_CONVERSION_FILE / CUSTOMER_CONVERSION_FILE instead, as part
of the same automated pipeline as Phase 0. The .ts file was archived
2026-09-07 (housekeeping pass) -- nothing here executes it.

OUTPUT
------
02_Processing/phase1_output/Ocean-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx
    YYYYMMDD is the INPUT file's date, not the date this script happens to
    run -- Phase 1 does not relabel which day's data this is. The second
    timestamp (YYYY-MM-DD-HH-MM, i.e. `date +%F-%H-%M`) is THIS RUN's
    start time, appended 2026-08-03 at Tolga's request so every Phase 1
    run produces its own distinct, trackable output file instead of
    silently overwriting the previous run's. phase1_output/ therefore
    accumulates one file per run rather than one file per input date --
    expected, not a leak; no retention/cleanup policy exists yet.
"""

import sys

# Help first (SHWX-00107). Asking for help must not start a run, so this sits above every
# import that creates folders or log files. Importing this module from a test skips it.
if __name__ == "__main__":
    from script_help import handle_help
    handle_help("run_phase01_ocean_obfuscation.py", """\
run_phase01_ocean_obfuscation.py - Phase 1, ocean: obfuscate and validate

What it does  Takes the newest Phase 0 ocean workbook, replaces every real value with
              its decoy through the conversion tables, resolves the container type
              to an ISO 6346 code, builds the shipment_id and renames the columns to
              their final English names.
Reads         02_Processing/phase0_output/Ocean-YYYYMMDD.xlsx  (the newest one)
              02_Processing/obfuscation/ConversionTable-*.csv
Writes        02_Processing/phase1_output/Ocean-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx
              (every run gets its own file)
              02_Processing/logs/
Database      Not used.
Arguments     None. Start it with:
                  python3 run_phase01_ocean_obfuscation.py
Stops when    The newest Phase 0 file was saved before the newest source export (run
              Phase 0 again), or a value has no entry in its conversion table. The column and value are
              written to 02_Processing/logs/pipeline-error-log.csv and no output file
              is written. Fix the conversion table (both copies), then run it again.
Next step     python3 run_phase02_ocean_fcl_lcl_split.py
""")

import sys
from pathlib import Path
from datetime import datetime

import pandas as pd

from config import (
    LOGGER_NAME,
    LOG_DIR,
    PHASE0_OUTPUT_DIR,
    PHASE1_OUTPUT_DIR,
    OBFUSCATION_DIR,
    PHASE0_OCEAN_FILE_PREFIX,
    SEA_TABLE,
    SHIPMENT_ID_COLUMN,
    CONTAINER_20FT_COLUMN,
    CONTAINER_40FT_COLUMN,
    CONTAINER_TYPE_COLUMN,
    DEBUG_ROW_ID_COLUMN,
)


def ensure_directories() -> None:
    """
    Creates every directory this script touches, if missing. Must run
    before configure_logging() so logs/ exists when the log file handler
    tries to create pipeline-ocean-phase1-*.log. Uses print() here (not
    log) because the logger is not set up yet -- same pattern as Phase 0's
    runner.
    """
    for label, path in {
        "logs":                            LOG_DIR,
        "phase0_output (Phase 1 input)":    PHASE0_OUTPUT_DIR,
        "phase1_output (Phase 1 output)":   PHASE1_OUTPUT_DIR,
    }.items():
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)
            print(f"[setup] Created directory: {path}")


def find_latest_phase0_ocean_file() -> Path:
    """
    Picks the most recent Ocean-YYYYMMDD.xlsx in PHASE0_OUTPUT_DIR.
    YYYYMMDD sorts lexicographically = chronologically, so a plain sorted()
    on the filenames is sufficient -- no date parsing needed.

    Raises FileNotFoundError if none exist. Phase 1 cannot silently
    "succeed" having obfuscated nothing.
    """
    candidates = sorted(PHASE0_OUTPUT_DIR.glob(f"{PHASE0_OCEAN_FILE_PREFIX}-*.xlsx"))
    if not candidates:
        raise FileNotFoundError(
            f"No '{PHASE0_OCEAN_FILE_PREFIX}-*.xlsx' files found in {PHASE0_OUTPUT_DIR}. "
            f"Run Phase 0 first."
        )
    return candidates[-1]


def stop_if_phase0_is_out_of_date() -> None:
    """Phase 0 must run again when a raw export arrived after it was written (SHWX-00107)."""
    from config import SOURCE_OCEAN
    from input_freshness import newest_source_export, stop_if_older
    try:
        source = find_latest_phase0_ocean_file()
    except FileNotFoundError:
        return  # reported inside the run, with its own message
    stop_if_older(
        source, newest_source_export(SOURCE_OCEAN),
        what="The newest Phase 0 ocean file", newer_what="Newest source export",
        earlier_step="run_phase00_ocean_consolidation.py",
    )


def check_container_type_warnings(df: pd.DataFrame, log) -> list[str]:
    """
    Surfaces ONE non-fatal data-quality condition on KONTEYNER TIPI/
    20 KONTEYNER ADEDI/40 KONTEYNER ADEDI, confirmed by Tolga
    2026-09-16 -- Phase 1's own copy of
    run_phase00_ocean_consolidation.py's function of the same name
    (duplicated, matching write_flat_excel()'s existing per-runner
    duplication rather than a new shared module). MUST run BEFORE
    apply_container_type_obfuscation() (part of OBFUSCATION_STEPS) --
    it needs to see KONTEYNER TIPI's ORIGINAL raw business-term value,
    not the already-resolved ISO code.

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

    Takes log as a parameter (unlike Phase 0's copy, which uses the
    module-level log) since this runner's logger isn't configured until
    after configure_logging() runs, inside the __main__ block.
    """
    from pipeline_logger import record_error

    twenty = pd.to_numeric(df[CONTAINER_20FT_COLUMN], errors="coerce").fillna(0)
    forty = pd.to_numeric(df[CONTAINER_40FT_COLUMN], errors="coerce").fillna(0)
    container_type = df[CONTAINER_TYPE_COLUMN]

    condition_a = ((twenty > 0) | (forty > 0)) & container_type.isna()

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


def write_flat_excel(df: pd.DataFrame, output_dir: Path, source_path: Path, run_timestamp: datetime) -> Path:
    """
    Writes df to {source_path.stem}-{run_timestamp}{source_path.suffix}
    in output_dir.

    2026-08-03: run_timestamp is now appended to the filename, at Tolga's
    request, so every Phase 1 run produces its own distinct output file
    instead of silently overwriting whatever the previous run against
    the same Phase 0 input wrote. Formatted %Y-%m-%d-%H-%M (matching
    `date +%F-%H-%M` exactly, per the request) -- deliberately coarser
    than the run log's own timestamp, which includes seconds. Two runs
    starting within the same minute would collide and overwrite each
    other; not handled, since a Phase 1 run takes a few seconds and
    back-to-back same-minute runs are not an expected pattern.

    2026-09-10: shipment_id's cell number format is explicitly forced to
    plain integer ("0") after the write. Without this, Excel's default
    "General" format switches a 14-digit number to scientific notation
    for DISPLAY purposes only (e.g. 2.026E+13) -- the .xlsx file's own
    stored value was never actually wrong, floats have ~15-17 significant
    digits of precision, comfortably more than shipment_id needs. The
    real risk is a later CSV export, which captures the DISPLAYED string
    rather than the underlying exact value -- confirmed by Tolga
    reproducing exactly this on a real Phase 1 run. Explicit integer
    formatting removes the ambiguity at the source rather than requiring
    every downstream consumer to know to re-parse a scientific-notation
    string correctly.
    """
    timestamp_str = run_timestamp.strftime("%Y-%m-%d-%H-%M")
    out_name = f"{source_path.stem}-{timestamp_str}{source_path.suffix}"
    out_path = output_dir / out_name
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=SEA_TABLE, index=False)

        worksheet = writer.sheets[SEA_TABLE]
        shipment_id_col_idx = df.columns.get_loc(SHIPMENT_ID_COLUMN) + 1  # openpyxl columns are 1-indexed
        for row_idx in range(2, len(df) + 2):  # row 1 is the header; data starts row 2
            worksheet.cell(row=row_idx, column=shipment_id_col_idx).number_format = "0"
    return out_path


if __name__ == "__main__":

    exit_code    = 0
    rows_written = 0
    collected_warnings: list[str] = []

    RUN_START = datetime.now()
    ensure_directories()

    from pipeline_logger import (
        configure_logging,
        close_logging,
        flush_error_log,
        log_run_started,
        log_run_completed,
        record_error,
    )
    configure_logging(RUN_START, mode="ocean-phase1")

    import logging
    log = logging.getLogger(LOGGER_NAME)

    # Imported after configure_logging() so a broken engine import lands
    # in the run log, not just the terminal -- matches Phase 0's pattern
    # of deferring engine imports until logging is live.
    from obfuscation_engine import OBFUSCATION_STEPS, ObfuscationValidationError, apply_output_stage_rename, generate_shipment_id

    stop_if_phase0_is_out_of_date()

    log.info("=" * 60)
    log.info(f"SHIPPINGWORX PHASE 1 -- OCEAN OBFUSCATION  {RUN_START.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"Input  : {PHASE0_OUTPUT_DIR}")
    log.info(f"Tables : {OBFUSCATION_DIR}")
    log.info(f"Output : {PHASE1_OUTPUT_DIR}")
    log.info("=" * 60)

    try:
        source_path = find_latest_phase0_ocean_file()
        log.info(f"Runner -> reading '{source_path.name}'")

        df = pd.read_excel(source_path, sheet_name=SEA_TABLE)
        original_row_count = len(df)

        log_run_started(1)

        # Surface (never hard-fail on) container-type/count data-quality
        # conditions -- confirmed 2026-09-16. Must run BEFORE the
        # OBFUSCATION_STEPS loop: apply_container_type_obfuscation() (in
        # that list) resolves KONTEYNER TIPI to its ISO code, and this
        # check needs to see the original raw business-term value.
        # Collected, not logged immediately -- see
        # check_container_type_warnings()'s own docstring.
        collected_warnings.extend(check_container_type_warnings(df, log))

        # Hard stop on the same condition for any shipment that is not a
        # known exception (ADR 019). Before any obfuscation step.
        from container_type_gate import enforce_container_type_present
        enforce_container_type_present(df)

        for tag, step_fn in OBFUSCATION_STEPS:
            log.info(f"Runner -> step '{tag}'")
            counts = step_fn(df, OBFUSCATION_DIR)

            for col, n in counts.items():
                log.info(f"  {col}: {n} replaced")

        # Integrity check: obfuscation must never add or remove rows.
        if len(df) != original_row_count:
            raise RuntimeError(
                f"Row count changed during obfuscation: {original_row_count} -> {len(df)}. "
                "Aborting save -- this indicates a bug in obfuscation_engine.py, not a data issue."
            )

        # OUTPUT-STAGE COLUMN RENAME -- the deliberate LAST transformation,
        # called explicitly here rather than looped through OBFUSCATION_STEPS
        # above. See obfuscation_engine.apply_output_stage_rename()'s
        # docstring and config.py's OUTPUT-STAGE COLUMN RENAME section for
        # why this is a separate, explicit call: every OBFUSCATION_STEPS
        # entry replaces VALUES within existing columns, while this
        # restructures the DataFrame's entire column NAME/SET wholesale --
        # a fundamentally different kind of operation that belongs as its
        # own visible step here, not hidden inside that generic loop.
        log.info("Runner -> step 'output_stage_rename'")
        columns_before = set(df.columns)
        df = apply_output_stage_rename(df, OBFUSCATION_DIR)
        columns_after = set(df.columns)
        log.info(
            f"  {len(columns_before) - len(columns_after)} column(s) dropped, "
            f"{len(columns_after)} column(s) remain"
        )

        # Row count must still be unchanged after the rename -- a rename/
        # drop operation should never touch rows, but this is cheap
        # insurance against a future bug in apply_output_stage_rename().
        if len(df) != original_row_count:
            raise RuntimeError(
                f"Row count changed during output-stage rename: {original_row_count} -> {len(df)}. "
                "Aborting save -- this indicates a bug in obfuscation_engine.py, not a data issue."
            )

        # SHIPMENT_ID -- fact table primary key, per ADR 016. Runs AFTER
        # the output-stage rename (reads cargo_id/position_id/
        # booking_date by their final renamed names) -- see
        # generate_shipment_id()'s own docstring in obfuscation_engine.py
        # for the full formula and hard-fail policies.
        log.info("Runner -> step 'shipment_id'")
        counts = generate_shipment_id(df, OBFUSCATION_DIR)
        for col, n in counts.items():
            log.info(f"  {col}: {n} generated")

        out_path = write_flat_excel(df, PHASE1_OUTPUT_DIR, source_path, RUN_START)
        rows_written = len(df)

        log.info(f"Runner -> {rows_written} row(s) written to '{out_path}'.")
        print(f"\nPhase 1 complete: {rows_written} row(s) -> {out_path}\n")

    except FileNotFoundError as missing_input_err:
        record_error("Pipeline", "Missing Input", str(missing_input_err).split("\n")[0])
        log.critical(f"PIPELINE STOPPED -- NO PHASE 0 INPUT\n{missing_input_err}")
        exit_code = 1

    except ObfuscationValidationError as obf_err:
        # One record_error() row per affected column -- same pattern
        # run_phase00_ocean_consolidation.py uses for schema validation
        # failures, so pipeline-error-log.csv stays consistently
        # structured across phases.
        for col, values in obf_err.unmapped_by_column.items():
            record_error(
                source_path.name,
                "Obfuscation Gap",
                f"[{obf_err.step}] {col}: {len(values)} unmapped value(s): {sorted(values)}",
            )
        log.critical(f"PIPELINE STOPPED -- OBFUSCATION GAP\n{obf_err}")
        exit_code = 1

    except Exception as fatal_err:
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
            f"PHASE 1 -- RUN {'COMPLETE' if success else 'FAILED'}  "
            f"{elapsed:.1f}s  |  {rows_written} rows  |  {error_count} error(s)"
        )
        log.info("=" * 60)

        close_logging(run_end)

    sys.exit(exit_code)
