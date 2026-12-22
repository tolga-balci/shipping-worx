"""
File: test_input_freshness.py
Layer: 02_Processing / Test
Responsibility: prove that a script refuses an out-of-date input file and says which
                step to run first (SHWX-00107).

Plain Python, no database and no throwaway cluster. File times are set with
os.utime inside temporary folders, so the real project folders are never read or
written. Database login variables point to a closed port: a script that got past
the check would fail on the connection, and the test only asks whether the
"out of date" message appeared.

What is checked
---------------
1. input_freshness: raw export names are read correctly, an older input is
   reported, an equal or newer input and a missing upstream file are not.
2. The ocean loader refuses an FCL or LCL file saved before the newest Phase 1
   file, and a pair from two different split runs.
3. The air loader refuses an air file saved before the newest Phase 0 air file.
4. The split refuses a Phase 1 file saved before the newest Phase 0 file.
5. In each case a current input passes the check.

Run: python3 test_input_freshness.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from input_freshness import describe_if_older, describe_if_pair_differs, newest_saved, newest_source_export  # noqa: E402

ENV = dict(os.environ, DB_HOST="127.0.0.1", DB_PORT="1", DB_NAME="none", DB_USER="none", DB_PASSWORD="none")
failures = []


def check(condition: bool, label: str) -> None:
    print(("PASS  " if condition else "FAIL  ") + label)
    if not condition:
        failures.append(label)


def stamp(path: Path, when: datetime) -> Path:
    """Create the file if needed and set its saved time."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    seconds = when.timestamp()
    os.utime(path, (seconds, seconds))
    return path


EARLY, MIDDLE, LATE = datetime(2026, 12, 17, 9, 0), datetime(2026, 12, 17, 13, 0), datetime(2026, 12, 18, 8, 0)

# ---------------------------------------------------------------- 1. the helper
with tempfile.TemporaryDirectory() as tmp:
    raw = Path(tmp)
    for name in ("31102026_0705_ade2a_MES.xlsx", "17122026_0701_f2602.XLS", "16122026_2300_aaaa1.xls",
                 "notes.txt", "99999999_0000_bad.xls"):
        (raw / name).touch()
    (raw / "archive").mkdir()
    newest = newest_source_export(raw)
    check(newest is not None and newest[1] == "17122026_0701_f2602.XLS" and newest[0] == datetime(2026, 12, 17, 7, 1),
          "newest raw export is read from the date and time in its name")
    check(newest_source_export(raw / "missing") is None, "a missing raw folder is not a problem")

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    path = stamp(folder / "Ocean-20261217.xlsx", MIDDLE)
    kwargs = dict(what="The input", newer_what="The upstream file", earlier_step="the earlier step")
    older = describe_if_older(path, (LATE, "up.xlsx"), **kwargs)
    check(older is not None and "out of date" in older and "the earlier step" in older and "up.xlsx" in older,
          "an input saved before the upstream file is reported with the step to run")
    check(describe_if_older(path, (MIDDLE, "up.xlsx"), **kwargs) is None, "an input saved at the same time passes")
    check(describe_if_older(path, (EARLY, "up.xlsx"), **kwargs) is None, "an input saved after the upstream file passes")
    check(describe_if_older(path, None, **kwargs) is None, "nothing upstream to compare with passes")
    check(describe_if_older(folder / "gone.xlsx", (LATE, "up.xlsx"), **kwargs) is None, "a missing input is left to the script")
    check(newest_saved(folder, "Ocean-*.xlsx") == (MIDDLE, "Ocean-20261217.xlsx"), "newest saved file is found by pattern")

check(describe_if_pair_differs("Ocean-FCL-2026-12-22-15-49.csv", "Ocean-LCL-2026-12-22-15-49.csv") is None,
      "an FCL and LCL file of one run pass")
differing = describe_if_pair_differs("Ocean-FCL-2026-12-22-15-49.csv", "Ocean-LCL-2026-09-29-13-27.csv")
check(differing is not None and "not from the same split run" in differing, "files of two split runs are reported")


# ---------------------------------------------------------------- scripts in a temporary tree
def build_tree(tmp: Path, scripts: list[str]) -> Path:
    scripts_dir = tmp / "scripts"
    scripts_dir.mkdir()
    for name in scripts + ["script_help.py", "input_freshness.py"]:
        shutil.copy(SCRIPTS / name, scripts_dir / name)
    return scripts_dir


def run(scripts_dir: Path, script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(scripts_dir / script), *args], cwd=scripts_dir,
                          env=ENV, capture_output=True, text=True, timeout=120, input="")


OCEAN_LOADER = "run_phase02_ocean_fcl_lcl_load.py"
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    scripts_dir = build_tree(tmp, [OCEAN_LOADER, "shipment_load_helpers.py"])
    stamp(tmp / "phase1_output" / "Ocean-20261217-2026-12-17-13-26.xlsx", MIDDLE)
    fcl = stamp(tmp / "phase2_output" / "Ocean-FCL-2026-12-17-09-00.csv", EARLY)
    lcl = stamp(tmp / "phase2_output" / "Ocean-LCL-2026-12-17-09-00.csv", EARLY)
    result = run(scripts_dir, OCEAN_LOADER, "--fcl-file", str(fcl), "--lcl-file", str(lcl), "--dry-run")
    check(result.returncode == 1 and "out of date" in result.stderr and "run_phase02_ocean_fcl_lcl_split.py" in result.stderr
          and "Traceback" not in result.stderr, "ocean loader: files older than the Phase 1 file are refused, split named")
    os.utime(fcl, (LATE.timestamp(),) * 2)
    os.utime(lcl, (LATE.timestamp(),) * 2)
    result = run(scripts_dir, OCEAN_LOADER, "--fcl-file", str(fcl), "--lcl-file", str(lcl), "--dry-run")
    check("out of date" not in result.stderr and "not from the same split run" not in result.stderr,
          "ocean loader: files newer than the Phase 1 file pass the check")
    other = stamp(tmp / "phase2_output" / "Ocean-LCL-2026-12-18-10-00.csv", LATE)
    result = run(scripts_dir, OCEAN_LOADER, "--fcl-file", str(fcl), "--lcl-file", str(other), "--dry-run")
    check(result.returncode == 1 and "not from the same split run" in result.stderr and "Traceback" not in result.stderr,
          "ocean loader: an FCL and an LCL file of different runs are refused")

AIR_LOADER = "run_phase02_air_load.py"
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    scripts_dir = build_tree(tmp, [AIR_LOADER, "shipment_load_helpers.py"])
    stamp(tmp / "phase0_output" / "Air-20261217.xlsx", MIDDLE)
    air = stamp(tmp / "phase1_output" / "Air-20261217-2026-12-17-09-00.xlsx", EARLY)
    result = run(scripts_dir, AIR_LOADER, "--air-file", str(air), "--dry-run")
    check(result.returncode == 1 and "out of date" in result.stderr and "run_phase01_air_obfuscation.py" in result.stderr
          and "Traceback" not in result.stderr, "air loader: a file older than the Phase 0 file is refused, Phase 1 named")
    os.utime(air, (LATE.timestamp(),) * 2)
    result = run(scripts_dir, AIR_LOADER, "--air-file", str(air), "--dry-run")
    check("out of date" not in result.stderr, "air loader: a file newer than the Phase 0 file passes the check")

SPLIT = "run_phase02_ocean_fcl_lcl_split.py"
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    scripts_dir = build_tree(tmp, [SPLIT, "container_split.py"])
    stamp(tmp / "phase0_output" / "Ocean-20261217.xlsx", MIDDLE)
    phase1 = stamp(tmp / "phase1_output" / "Ocean-20261217-2026-12-17-09-00.xlsx", EARLY)
    result = run(scripts_dir, SPLIT)
    check(result.returncode == 1 and "out of date" in result.stderr and "run_phase01_ocean_obfuscation.py" in result.stderr
          and "Traceback" not in result.stderr, "split: a Phase 1 file older than the Phase 0 file is refused, Phase 1 named")
    check(not (tmp / "phase2_output").exists(), "split: nothing was written when the input is out of date")
    os.utime(phase1, (LATE.timestamp(),) * 2)
    result = run(scripts_dir, SPLIT)
    check("out of date" not in result.stderr, "split: a Phase 1 file newer than the Phase 0 file passes the check")

print()
if failures:
    print(f"{len(failures)} check(s) FAILED")
    sys.exit(1)
print("All checks passed")
