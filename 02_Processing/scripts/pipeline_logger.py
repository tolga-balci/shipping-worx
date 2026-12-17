"""
File: pipeline_logger.py
Layer: 00_Infrastructure / Logging
Responsibility: Centralised logging setup for the ShippingWorx pipeline.

HOW LOG FILES WORK
-------------------
Each pipeline run produces exactly one log file.

The file is created at run start with a PENDING name:
    logs/pipeline-YYYY-MM-DD-HH-MM-to-PENDING.log

When the run ends, the file is closed and renamed:
    logs/pipeline-YYYY-MM-DD-HH-MM-to-YYYY-MM-DD-HH-MM.log

The first timestamp is the run start. The second is the run end.
This makes it trivial to find the log for a specific run and to know
how long it took, without opening the file.

Example: pipeline-2026-06-01-07-00-to-2026-06-01-07-03.log
         Run started at 07:00, completed at 07:03.

All log files accumulate in the logs/ folder indefinitely.
Delete old ones manually when no longer needed.

HOW THE ERROR LOG WORKS
------------------------
The error log is a single CSV file that accumulates errors from ALL runs:
    logs/pipeline-error-log.csv

It is never deleted or rebuilt. Each run APPENDS new error rows.
Each row carries Run_Start and Run_End columns so you can correlate
any error row directly to the matching .log file for that run.

Columns: Run_Start | Run_End | FileName | Reason | Message

A run with zero errors appends nothing. Open the file to see the full
error history across all runs, newest rows at the bottom.

WHERE DO LOGS GO — complete list
----------------------------------
[A] logs/pipeline-START-to-END.log
    Full detail. Every INFO/WARNING/ERROR/CRITICAL with timestamps.
    One file per run. Open in any text editor.

[B] logs/pipeline-error-log.csv
    Errors only. Append-only across all runs.
    Open in Excel for easy filtering by date, reason, or filename.

[C] Event Viewer > Windows Logs > Application, Source = PIPELINE_NAME
    One summary entry per run (start + success/failure).
    Requires one-time admin setup via install_scheduled_task.bat.

[D] Task Scheduler > ShippingWorx > Update Deniz Data > History tab
    Task Scheduler's own events only: triggered / started / exit code.
    Exit code 0 = success. Exit code 1 = failure.
    Our detailed messages do NOT appear here — use [A] for those.
"""

import csv
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional

from config import (
    PIPELINE_NAME,
    LOGGER_NAME,
    LOG_DIR,
    ERROR_LOG_FILE,
)

LOG_FORMAT  = "%(asctime)s [%(levelname)-8s] %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Timestamp format used in log filenames and error log columns.
# Must match across log files and error log rows so they are easily correlated.
TIMESTAMP_FORMAT = "%Y-%m-%d-%H-%M-%S"

EVENTLOG_SOURCE = PIPELINE_NAME
EVENTLOG_NAME   = "Application"

# ---------------------------------------------------------------------------
# Module-level state
# These are set by configure_logging() and read by close_logging().
# They are module-level (not class attributes) so every module that imports
# this file shares the same single logger state.
# ---------------------------------------------------------------------------
_file_handler:    Optional[logging.FileHandler] = None
_pending_log_path: Optional[Path] = None
_run_start_str:   Optional[str]  = None
# Stored verbatim from configure_logging()'s mode argument and reused as-is
# in close_logging(). Previously this was re-derived by splitting the
# pending filename on '-' and taking index [1] — which silently truncated
# any mode string containing a hyphen itself (e.g. 'ocean-phase0' -> 'ocean'
# on rename). Storing the original string sidesteps that entirely; fixed 2026-07-16.
_mode_str:        Optional[str]  = None

# In-memory error accumulator. Flushed at run end by flush_error_log().
_error_records: List[Dict[str, str]] = []


# ---------------------------------------------------------------------------
# Logging setup and teardown
# ---------------------------------------------------------------------------

def configure_logging(
    run_start: datetime,
    level: int = logging.INFO,
    mode: str = "ocean",
) -> None:
    """
    Sets up the pipeline logger with two handlers:

    Handler 1 — FileHandler writing to:
        logs/pipeline-{mode}-YYYY-MM-DD-HH-MM-SS-to-PENDING.log

    Handler 2 — StreamHandler writing to the terminal (stdout).

    The PENDING log file is renamed to its final name by close_logging()
    at the end of the run.

    Parameters
    ----------
    run_start : datetime
        The exact moment the pipeline run began.
        Used to build the start portion of the log filename.
    level : int
        Logging level (default: INFO).
    mode : str
        Transport mode label — 'ocean' or 'air'.
        Included in the log filename so ocean and air logs are
        immediately distinguishable in the logs/ folder, even
        when both runners start within the same minute.
        Example filenames:
          pipeline-ocean-2026-06-25-12-52-35-to-PENDING.log
          pipeline-air-2026-06-25-12-52-37-to-PENDING.log

    Must be called AFTER ensure_directories() so logs/ exists.
    Safe to call only once per process.
    """
    global _file_handler, _pending_log_path, _run_start_str, _mode_str

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)

    if logger.handlers:
        return  # Already configured — do not add duplicate handlers

    _run_start_str = run_start.strftime(TIMESTAMP_FORMAT)
    _mode_str = mode
    _pending_log_path = LOG_DIR / f"pipeline-{mode}-{_run_start_str}-to-PENDING.log"

    formatter = logging.Formatter(fmt=LOG_FORMAT, datefmt=DATE_FORMAT)

    # Handler 1: File — writes to the PENDING log file.
    _file_handler = logging.FileHandler(
        filename=_pending_log_path,
        mode="a",
        encoding="utf-8",
    )
    _file_handler.setFormatter(formatter)
    _file_handler.setLevel(level)
    logger.addHandler(_file_handler)

    # Handler 2: Terminal — mirrors everything to stdout.
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(level)
    logger.addHandler(console_handler)

    logger.info(
        f"Logger initialised. "
        f"Writing to: '{_pending_log_path.name}' (renamed at run end)."
    )


def close_logging(run_end: datetime) -> Optional[Path]:
    """
    Closes the log file handler and renames the log file from its PENDING
    name to the final timestamped name.

    Must be called LAST in the finally block — after all other log.info()
    calls and after flush_error_log() — because nothing can be logged
    after this function removes the file handler.

    Parameters
    ----------
    run_end : datetime
        The exact moment the pipeline run ended.

    Returns
    -------
    Path to the final renamed log file, or None if no file handler was set.
    """
    global _file_handler, _pending_log_path, _run_start_str, _mode_str

    logger = logging.getLogger(LOGGER_NAME)

    if _file_handler is None or _pending_log_path is None:
        return None

    # Flush and close the file handler so the OS releases the file lock.
    # On Windows, a file cannot be renamed while it is open.
    _file_handler.flush()
    _file_handler.close()
    logger.removeHandler(_file_handler)

    # Build the final filename now that we know the end time.
    run_end_str  = run_end.strftime(TIMESTAMP_FORMAT)
    # Use the mode string stored verbatim at configure_logging() time —
    # NOT re-derived from the pending filename. Splitting the filename on
    # '-' and taking index [1] used to silently truncate any mode string
    # that itself contains a hyphen (e.g. 'ocean-phase0' -> 'ocean').
    mode_prefix  = _mode_str or "unknown"
    final_name   = f"pipeline-{mode_prefix}-{_run_start_str}-to-{run_end_str}.log"
    final_path   = LOG_DIR / final_name

    try:
        _pending_log_path.rename(final_path)
    except Exception as rename_err:
        # If rename fails (e.g. a name collision on the same minute),
        # leave the PENDING file in place rather than losing the log.
        # Print to terminal since the file handler is already closed.
        print(
            f"[pipeline_logger] WARNING: could not rename log file to '{final_name}': "
            f"{rename_err}. File remains at '{_pending_log_path.name}'."
        )
        return _pending_log_path

    # Reset module state so configure_logging() can be called again if needed.
    _file_handler     = None
    _pending_log_path = None
    _run_start_str    = None
    _mode_str         = None

    return final_path


# ---------------------------------------------------------------------------
# Windows Application Event Log
# ---------------------------------------------------------------------------

def _write_windows_event(message: str, is_error: bool = False) -> None:
    """
    Writes one summary entry to the Windows Application Event Log.
    Uses PowerShell Write-EventLog — no extra Python packages required.
    Silently skipped on non-Windows systems or if source is not registered.

    Event IDs:
        1000 — Information (run started or completed successfully)
        1001 — Error       (run completed with failures)
    """
    if sys.platform != "win32":
        return

    entry_type = "Error" if is_error else "Information"
    event_id   = 1001 if is_error else 1000
    safe_msg   = message.replace("'", "''")

    ps_cmd = (
        f"Write-EventLog "
        f"-LogName '{EVENTLOG_NAME}' "
        f"-Source '{EVENTLOG_SOURCE}' "
        f"-EventId {event_id} "
        f"-EntryType {entry_type} "
        f"-Message '{safe_msg}'"
    )
    try:
        subprocess.run(
            ["powershell.exe", "-NonInteractive", "-Command", ps_cmd],
            capture_output=True,
            timeout=10,
        )
    except Exception:
        pass  # Never let a logging side-effect stop the pipeline


def log_run_started(new_file_count: int) -> None:
    """Writes a run-started entry to the Windows Application Event Log."""
    _write_windows_event(
        f"{PIPELINE_NAME} Pipeline started. "
        f"New files to process: {new_file_count}. "
        f"Log folder: {LOG_DIR}",
        is_error=False,
    )


def log_run_completed(
    success: bool,
    rows_written: int,
    error_count: int,
    elapsed_seconds: float,
) -> None:
    """
    Writes a run-completed entry to the Windows Application Event Log.
    Entry type is Error (red in Event Viewer) if the run failed.
    """
    status = "COMPLETED SUCCESSFULLY" if success else "FAILED"
    _write_windows_event(
        f"{PIPELINE_NAME} Pipeline {status}. "
        f"Rows written: {rows_written}. "
        f"Errors: {error_count}. "
        f"Duration: {elapsed_seconds:.1f}s. "
        f"See log folder for details: {LOG_DIR}",
        is_error=not success,
    )


# ---------------------------------------------------------------------------
# Structured error log
# ---------------------------------------------------------------------------

def record_error(filename: str, reason: str, message: str) -> None:
    """
    Adds one error record to the in-memory accumulator and immediately
    writes it to the run log at ERROR level.

    Each call produces exactly ONE row in pipeline-error-log.csv.
    For schema validation failures, call this once per issue type
    (once for unexpected columns, once for missing columns) so each
    row in the CSV is self-contained and machine-parseable.

    The timestamp is captured at call time so it reflects when the
    error actually occurred within the run.

    Parameters
    ----------
    filename : str   Source file where the error occurred.
    reason   : str   Human-readable category, e.g. "Schema Validation",
                     "File Read Error", "Database Write Error", "Fatal Error".
    message  : str   Concise single-line description. Newlines are stripped
                     automatically so the CSV row is always on one line.
    """
    # Strip newlines so the CSV row is always a single line.
    # This is what makes the file parseable with standard tools like awk.
    clean_message = message.replace("\r\n", " ").replace("\n", " ").replace("\r", " ").strip()

    _error_records.append({
        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "FileName":  filename,
        "Reason":    reason,
        "Message":   clean_message,
    })
    log = logging.getLogger(LOGGER_NAME)
    log.error(f"[{reason}] {filename}: {clean_message}")


def flush_error_log() -> int:
    """
    Appends all accumulated error records to pipeline-error-log.csv.
    Clears the in-memory accumulator. Returns the number of records written.

    CSV columns: Timestamp | FileName | Reason | Message

    APPEND behaviour:
        File does not exist → created with header row, then data rows.
        File already exists → data rows appended only (no duplicate header).
        Zero errors this run → nothing written, file unchanged.

    Every Message value is guaranteed to be a single line (newlines were
    stripped when record_error was called), so the file is always parseable
    with standard CSV tools.

    Example rows:
        2026-06-17 22:00,20052026.XLS,Schema Validation,Unexpected columns: ['X']
        2026-06-17 22:00,20052026.XLS,Schema Validation,Missing REQUIRED columns: ['Y']
    """
    log   = logging.getLogger(LOGGER_NAME)
    count = len(_error_records)

    if count == 0:
        log.info("Error log: 0 errors this run — nothing appended to pipeline-error-log.csv")
        _error_records.clear()
        return 0

    fieldnames = ["Timestamp", "FileName", "Reason", "Message"]
    file_exists = ERROR_LOG_FILE.exists()

    with open(ERROR_LOG_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerows(_error_records)

    log.warning(
        f"Error log: {count} error(s) appended to '{ERROR_LOG_FILE.name}'."
    )
    _error_records.clear()
    return count


def get_error_count() -> int:
    """Returns the number of errors accumulated so far in this run (before flush)."""
    return len(_error_records)
