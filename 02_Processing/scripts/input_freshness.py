"""
File: input_freshness.py
Layer: 02_Processing / Shared helper
Responsibility: stop a script that is about to work on an out-of-date input file
                (SHWX-00107).

Why this exists
---------------
Phase 1 and the split pick their input file on their own ("the newest one"), and
the loaders take the file names from the command line. If an earlier step was not
run again after new data arrived, the later step quietly works on old data and
nothing complains. This module compares file times and stops with a plain sentence
that names the step to run first.

The rule, one link at a time (an input is out of date when it was saved before
the file it is built from):

  raw source export  ->  Phase 0 output  ->  Phase 1 output  ->  split CSV  ->  load

There is no option to continue past this stop: the earlier step is cheap and
deterministic, so it is simply run again.

Standard library only, so it is safe to import before anything else.
"""

import re
import sys
from datetime import datetime
from pathlib import Path

# Raw exports are named DDMMYYYY_HHMM_<suffix>.xls or .xlsx (air adds _MES).
RAW_EXPORT_NAME = re.compile(r"^(\d{2})(\d{2})(\d{4})_?(\d{2})(\d{2})")

# (time, file name) of the newest file of a kind, or None when there is none.
Newest = tuple[datetime, str] | None


def newest_source_export(folder: Path) -> Newest:
    """Newest raw export in the folder, by the date and time in its file name."""
    best: Newest = None
    if not folder.is_dir():
        return None
    for path in folder.iterdir():
        match = RAW_EXPORT_NAME.match(path.name)
        if not match or path.suffix.lower() not in (".xls", ".xlsx"):
            continue
        day, month, year, hour, minute = (int(part) for part in match.groups())
        try:
            stamp = datetime(year, month, day, hour, minute)
        except ValueError:
            continue
        if best is None or stamp > best[0]:
            best = (stamp, path.name)
    return best


def newest_saved(folder: Path, pattern: str) -> Newest:
    """Most recently saved file in the folder that matches the pattern."""
    best: Newest = None
    if not folder.is_dir():
        return None
    for path in folder.glob(pattern):
        if path.name.startswith("~$"):  # Excel lock file
            continue
        stamp = datetime.fromtimestamp(path.stat().st_mtime)
        if best is None or stamp > best[0]:
            best = (stamp, path.name)
    return best


def describe_if_older(path: Path, newer: Newest, *, what: str, newer_what: str, earlier_step: str) -> str | None:
    """
    Plain-language message when `path` was saved before `newer`, otherwise None.
    A missing `newer` (nothing upstream to compare with) is never a problem.
    """
    if newer is None or not path.exists():
        return None
    saved = datetime.fromtimestamp(path.stat().st_mtime)
    if saved >= newer[0]:
        return None
    return (
        f"Nothing was run. {what} is out of date.\n"
        f"  {what}: {path.name}  (saved {saved:%Y-%m-%d %H:%M})\n"
        f"  {newer_what}: {newer[1]}  ({newer[0]:%Y-%m-%d %H:%M})\n"
        f"The newer file is not in {path.name}. Run {earlier_step} first, then start this script again."
    )


def stop_if_older(path: Path, newer: Newest, *, what: str, newer_what: str, earlier_step: str) -> None:
    """Print the message and exit 1 when the input is out of date."""
    message = describe_if_older(path, newer, what=what, newer_what=newer_what, earlier_step=earlier_step)
    if message:
        print(message, file=sys.stderr)
        sys.exit(1)


def describe_if_pair_differs(fcl_name: str, lcl_name: str) -> str | None:
    """
    The FCL and LCL file of one split run share the run time in their names
    (Ocean-FCL-<time>.csv and Ocean-LCL-<time>.csv). Different times mean the
    two files come from different runs.
    """
    pattern = re.compile(r"^Ocean-(?:FCL|LCL)-(.+)\.csv$")
    fcl, lcl = pattern.match(fcl_name), pattern.match(lcl_name)
    if not fcl or not lcl or fcl.group(1) == lcl.group(1):
        return None  # other naming: nothing to compare
    return (
        "Nothing was run. The FCL and LCL file are not from the same split run.\n"
        f"  FCL file: {fcl_name}\n"
        f"  LCL file: {lcl_name}\n"
        "Use the two files that run_phase02_ocean_fcl_lcl_split.py wrote together "
        "(the same date and time in both names)."
    )
