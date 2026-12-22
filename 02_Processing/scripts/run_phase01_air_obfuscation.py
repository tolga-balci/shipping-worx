"""
File: run_phase01_air_obfuscation.py
Layer: 02_Processing / Runner
Responsibility: Phase 1 -- read the most recent Phase 0 Air workbook, run
                every registered step from obfuscation_engine.py's
                AIR_OBFUSCATION_STEPS, and write one flat, obfuscated
                Excel workbook.

Air's exact counterpart to run_phase01_ocean_obfuscation.py (Ocean) -- see that
file's own docstring for the general design (zero business logic here,
everything handled by obfuscation_engine.py). Every structural difference
below exists because Air's schema, obfuscation steps, and column-rename
table genuinely differ from Ocean's, confirmed 2026-09-03:

  - Reads PHASE0_AIR_FILE_PREFIX ("Air-*.xlsx"), not PHASE0_OCEAN_FILE_PREFIX.
  - Sheet name is config.AIR_TABLE ("Air"), not config.SEA_TABLE.
  - Iterates obfuscation_engine.AIR_OBFUSCATION_STEPS, not OBFUSCATION_STEPS
    -- a genuinely different, shorter list: several Ocean steps have no
    Air equivalent at all (vessel, load_port_agent/discharge_port_agent/
    mother_carrier -- HAVAYOLU is never obfuscated, see config.py's AIR
    OBFUSCATION section -- final_destination, transshipment), and several
    Air-specific steps have no Ocean equivalent (mawb, air_load_port,
    air_discharge_port, air_karsi_pozisyon, air_carrier).
  - Calls apply_air_output_stage_rename() at the end, reading
    config.AIR_COLUMN_RENAME_FILE, not apply_output_stage_rename()/
    config.COLUMN_RENAME_FILE.

OUTPUT
------
02_Processing/phase1_output/Air-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx
    Same naming convention as Ocean's Phase 1 output -- see that runner's
    own docstring for the full rationale (input file's date, then this
    run's start time).
"""

import sys

# Help first (SHWX-00107). Asking for help must not start a run, so this sits above every
# import that creates folders or log files. Importing this module from a test skips it.
if __name__ == "__main__":
    from script_help import handle_help
    handle_help("run_phase01_air_obfuscation.py", """\
run_phase01_air_obfuscation.py - Phase 1, air: obfuscate and validate

What it does  Takes the newest Phase 0 air workbook, replaces every real value with
              its decoy through the conversion tables, builds the shipment_id and
              renames the columns to their final English names.
Reads         02_Processing/phase0_output/Air-YYYYMMDD.xlsx  (the newest one)
              02_Processing/obfuscation/ConversionTable-*.csv
Writes        02_Processing/phase1_output/Air-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx
              (every run gets its own file)
              02_Processing/logs/
Database      Not used.
Arguments     None. Start it with:
                  python3 run_phase01_air_obfuscation.py
Stops when    The newest Phase 0 file was saved before the newest source export (run
              Phase 0 again), or a value has no entry in its conversion table. The column and value are
              written to 02_Processing/logs/pipeline-error-log.csv and no output file
              is written. Fix the conversion table (both copies), then run it again.
Next step     python3 run_phase02_air_load.py --air-file <the Air xlsx> --dry-run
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
    PHASE0_AIR_FILE_PREFIX,
    AIR_TABLE,
    SHIPMENT_ID_COLUMN,
)


def ensure_directories() -> None:
    """
    Creates every directory this script touches, if missing. Must run
    before configure_logging() so logs/ exists when the log file handler
    tries to create pipeline-air-phase1-*.log. Uses print() here (not
    log) because the logger is not set up yet -- same pattern as Ocean's
    Phase 1 runner and Phase 0's runners.
    """
    for label, path in {
        "logs":                            LOG_DIR,
        "phase0_output (Phase 1 input)":    PHASE0_OUTPUT_DIR,
        "phase1_output (Phase 1 output)":   PHASE1_OUTPUT_DIR,
    }.items():
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)
            print(f"[setup] Created directory: {path}")


def find_latest_phase0_air_file() -> Path:
    """
    Picks the most recent Air-YYYYMMDD.xlsx in PHASE0_OUTPUT_DIR.
    YYYYMMDD sorts lexicographically = chronologically, so a plain
    sorted() on the filenames is sufficient -- no date parsing needed.
    Air's exact counterpart to find_latest_phase0_ocean_file().

    Raises FileNotFoundError if none exist. Phase 1 cannot silently
    "succeed" having obfuscated nothing.
    """
    candidates = sorted(PHASE0_OUTPUT_DIR.glob(f"{PHASE0_AIR_FILE_PREFIX}-*.xlsx"))
    if not candidates:
        raise FileNotFoundError(
            f"No '{PHASE0_AIR_FILE_PREFIX}-*.xlsx' files found in {PHASE0_OUTPUT_DIR}. "
            f"Run Phase 0 (air) first."
        )
    return candidates[-1]


def stop_if_phase0_is_out_of_date() -> None:
    """Phase 0 must run again when a raw export arrived after it was written (SHWX-00107)."""
    from config import SOURCE_AIR
    from input_freshness import newest_source_export, stop_if_older
    try:
        source = find_latest_phase0_air_file()
    except FileNotFoundError:
        return  # reported inside the run, with its own message
    stop_if_older(
        source, newest_source_export(SOURCE_AIR),
        what="The newest Phase 0 air file", newer_what="Newest source export",
        earlier_step="run_phase00_air_consolidation.py",
    )


def write_flat_excel(df: pd.DataFrame, output_dir: Path, source_path: Path, run_timestamp: datetime) -> Path:
    """
    Writes df to {source_path.stem}-{run_timestamp}{source_path.suffix}
    in output_dir. Identical naming convention to Ocean's Phase 1
    write_flat_excel() -- see that function's docstring for the full
    rationale. Sheet name here is config.AIR_TABLE, not config.SEA_TABLE.

    2026-09-10: shipment_id's cell number format is explicitly forced to
    plain integer ("0") after the write -- identical fix and rationale
    to Ocean's write_flat_excel(); see that function's docstring for the
    full explanation (Excel's "General" format displays a 14-digit
    number in scientific notation, which a later CSV export would
    capture literally rather than the underlying exact value).
    """
    timestamp_str = run_timestamp.strftime("%Y-%m-%d-%H-%M")
    out_name = f"{source_path.stem}-{timestamp_str}{source_path.suffix}"
    out_path = output_dir / out_name
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=AIR_TABLE, index=False)

        worksheet = writer.sheets[AIR_TABLE]
        shipment_id_col_idx = df.columns.get_loc(SHIPMENT_ID_COLUMN) + 1  # openpyxl columns are 1-indexed
        for row_idx in range(2, len(df) + 2):  # row 1 is the header; data starts row 2
            worksheet.cell(row=row_idx, column=shipment_id_col_idx).number_format = "0"
    return out_path


if __name__ == "__main__":

    exit_code    = 0
    rows_written = 0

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
    configure_logging(RUN_START, mode="air-phase1")

    import logging
    log = logging.getLogger(LOGGER_NAME)

    # Imported after configure_logging() so a broken engine import lands
    # in the run log, not just the terminal -- matches Ocean's Phase 1
    # runner and Phase 0's pattern of deferring engine imports until
    # logging is live.
    from obfuscation_engine import (
        AIR_OBFUSCATION_STEPS,
        ObfuscationValidationError,
        apply_air_output_stage_rename,
        generate_shipment_id,
    )

    stop_if_phase0_is_out_of_date()

    log.info("=" * 60)
    log.info(f"SHIPPINGWORX PHASE 1 -- AIR OBFUSCATION  {RUN_START.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"Input  : {PHASE0_OUTPUT_DIR}")
    log.info(f"Tables : {OBFUSCATION_DIR}")
    log.info(f"Output : {PHASE1_OUTPUT_DIR}")
    log.info("=" * 60)

    try:
        source_path = find_latest_phase0_air_file()
        log.info(f"Runner -> reading '{source_path.name}'")

        df = pd.read_excel(source_path, sheet_name=AIR_TABLE)
        original_row_count = len(df)

        log_run_started(1)

        for tag, step_fn in AIR_OBFUSCATION_STEPS:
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

        # AIR OUTPUT-STAGE COLUMN RENAME -- the deliberate LAST
        # transformation, called explicitly here rather than looped
        # through AIR_OBFUSCATION_STEPS above. Same reasoning as Ocean's
        # Phase 1 runner: every AIR_OBFUSCATION_STEPS entry replaces
        # VALUES within existing columns, while this restructures the
        # DataFrame's entire column NAME/SET wholesale.
        log.info("Runner -> step 'air_output_stage_rename'")
        columns_before = set(df.columns)
        df = apply_air_output_stage_rename(df, OBFUSCATION_DIR)
        columns_after = set(df.columns)
        log.info(
            f"  {len(columns_before) - len(columns_after)} column(s) dropped, "
            f"{len(columns_after)} column(s) remain"
        )

        # Row count must still be unchanged after the rename -- a rename/
        # drop operation should never touch rows, but this is cheap
        # insurance against a future bug in apply_air_output_stage_rename().
        if len(df) != original_row_count:
            raise RuntimeError(
                f"Row count changed during output-stage rename: {original_row_count} -> {len(df)}. "
                "Aborting save -- this indicates a bug in obfuscation_engine.py, not a data issue."
            )

        # SHIPMENT_ID -- fact table primary key, per ADR 016, SHARED with
        # Ocean's runner. Runs AFTER the output-stage rename (reads
        # cargo_id/position_id/booking_date by their final renamed
        # names) -- see generate_shipment_id()'s own docstring in
        # obfuscation_engine.py for the full formula and hard-fail
        # policies.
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
        # Ocean's Phase 1 runner uses, so pipeline-error-log.csv stays
        # consistently structured across both modes.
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

        log.info("=" * 60)
        log.info(
            f"PHASE 1 -- RUN {'COMPLETE' if success else 'FAILED'}  "
            f"{elapsed:.1f}s  |  {rows_written} rows  |  {error_count} error(s)"
        )
        log.info("=" * 60)

        close_logging(run_end)

    sys.exit(exit_code)
