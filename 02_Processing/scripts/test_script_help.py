"""
File: test_script_help.py
Layer: 02_Processing / Test
Responsibility: prove that help and argument handling of the seven run scripts
                never starts a run (SHWX-00107).

Plain Python, no database, no throwaway cluster. Each case starts the script as
a separate process, exactly as a person would, from an empty temporary folder.
Database login variables point to a closed port, so a script that tried to
connect would fail loudly instead of passing by luck.

What is checked
---------------
1. `--help` and `-h` exit 0, print the help and name the run guide, for all seven scripts.
2. A script without arguments stops on an unknown argument: exit 2, one plain sentence.
3. A loader started with no arguments prints the full help screen and exits 2.
4. A loader with a missing argument says what is missing and that nothing was run.
5. A real load asks whether the earlier step ran. Only "y" continues; "n", Enter and
   no terminal all stop before the database is touched. A rehearsal never asks.
6. None of the above creates, changes or removes a file in the output or log folders.

Run: python3 test_script_help.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
PROCESSING = SCRIPTS.parent
WATCHED = [PROCESSING / name for name in ("logs", "phase0_output", "phase1_output", "phase2_output")]

NO_ARGUMENT_SCRIPTS = [
    "run_phase00_ocean_consolidation.py",
    "run_phase00_air_consolidation.py",
    "run_phase01_ocean_obfuscation.py",
    "run_phase01_air_obfuscation.py",
    "run_phase02_ocean_fcl_lcl_split.py",
]
LOADERS = {
    "run_phase02_ocean_fcl_lcl_load.py": ["--fcl-file", "--lcl-file"],
    "run_phase02_air_load.py": ["--air-file"],
}
ALL_SCRIPTS = NO_ARGUMENT_SCRIPTS + list(LOADERS)

ENV = dict(os.environ, DB_HOST="127.0.0.1", DB_PORT="1", DB_NAME="none", DB_USER="none", DB_PASSWORD="none")

failures = []


def check(condition: bool, label: str) -> None:
    print(("PASS  " if condition else "FAIL  ") + label)
    if not condition:
        failures.append(label)


def snapshot() -> dict:
    """Name, size and modification time of every file in the watched folders."""
    state = {}
    for folder in WATCHED:
        if folder.exists():
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    stat = path.stat()
                    state[str(path)] = (stat.st_size, stat.st_mtime_ns)
    return state


def run(script: str, *args: str, answer: str = "") -> subprocess.CompletedProcess:
    """Start a script as a person would. `answer` is what they type at a question."""
    with tempfile.TemporaryDirectory() as workdir:
        return subprocess.run(
            [sys.executable, str(SCRIPTS / script), *args],
            cwd=workdir, env=ENV, capture_output=True, text=True, timeout=60, input=answer,
        )


before = snapshot()

for script in ALL_SCRIPTS:
    for flag in ("--help", "-h"):
        result = run(script, flag)
        check(result.returncode == 0, f"{script} {flag}: exit 0")
        check(script in result.stdout and "Run Guide" in result.stdout,
              f"{script} {flag}: prints its help and names the run guide")

for script in NO_ARGUMENT_SCRIPTS:
    result = run(script, "--bogus")
    check(result.returncode == 2, f"{script} --bogus: exit 2")
    check("Nothing was run" in result.stderr and "takes no arguments" in result.stderr,
          f"{script} --bogus: says in plain words that nothing was run")

for script, required in LOADERS.items():
    result = run(script)
    check(result.returncode == 2, f"{script} with no arguments: exit 2")
    check(all(name in result.stdout for name in required) and "Example" in result.stdout,
          f"{script} with no arguments: prints the arguments and an example")
    result = run(script, "--dry-run")
    check(result.returncode == 2, f"{script} --dry-run only: exit 2")
    check("Nothing was run" in result.stderr and "missing" in result.stderr
          and all(name in result.stderr for name in required),
          f"{script} --dry-run only: names the missing arguments")
    check("Traceback" not in result.stderr and "psycopg2" not in result.stderr,
          f"{script} --dry-run only: no Python traceback")

LOAD_ARGS = {
    "run_phase02_ocean_fcl_lcl_load.py": ["--fcl-file", "no-such-FCL.csv", "--lcl-file", "no-such-LCL.csv"],
    "run_phase02_air_load.py": ["--air-file", "no-such-Air.xlsx"],
}
EARLIER_STEP = {
    "run_phase02_ocean_fcl_lcl_load.py": "run_phase02_ocean_fcl_lcl_split.py",
    "run_phase02_air_load.py": "run_phase01_air_obfuscation.py",
}
for script, load_args in LOAD_ARGS.items():
    for label, typed in (("n", "n\n"), ("Enter", "\n"), ("no terminal", None)):
        result = run(script, *load_args, answer=typed or "") if typed is not None else run(script, *load_args)
        check(result.returncode == 1, f"{script} real load, answer {label}: exit 1")
        check("REAL load" in result.stdout and EARLIER_STEP[script] in result.stdout,
              f"{script} real load, answer {label}: asks and names the earlier step")
        check("Nothing was changed" in result.stderr and "Traceback" not in result.stderr
              and "psycopg2" not in result.stderr,
              f"{script} real load, answer {label}: stops in plain words before the database")
    result = run(script, *load_args, "--dry-run", answer="n\n")
    check("REAL load" not in result.stdout, f"{script} --dry-run: never asks the question")
    result = run(script, *load_args, "--yes")
    check("REAL load" not in result.stdout, f"{script} --yes: skips the question")

check(snapshot() == before, "no file in logs/ or phase0..2_output/ was created, changed or removed")

print()
if failures:
    print(f"{len(failures)} check(s) FAILED")
    sys.exit(1)
print("All checks passed")
