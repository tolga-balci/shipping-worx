"""
File: test_air_load_match.py

End-to-end scenarios for the air loader's match check and its handling of rows
without a shipment_key (SHWX-00105, ADR 020 section 7). The ocean loader has the
same scenarios in test_ocean_load_replace.py.

The real loader run_phase02_air_load.py is run, unmodified, against a throwaway
PostgreSQL cluster that this script creates in a temporary directory and deletes
afterwards. It never connects to shipping_worx. The cluster and the dummy rows
come from test_load_freshness.py.

Needs PostgreSQL's initdb and pg_ctl on PATH.
Run: python3 test_air_load_match.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_load_freshness import AIR_LOADER, Harness, frame  # noqa: E402

TABLE = "fact.air_shipments"
OLD, NEW = "2026-01-01 07:00:00", "2026-02-01 07:00:00"

# (shipment_id, cargo_id, position_id, shipment_key); None means an empty key.
A = (20260000100001, 1, 1, "x")
B = (20260000200002, 2, 2, "x")
A_NEW_POSITION = (20260000100002, 1, 2, "x")     # same year, key and cargo number as A
A_NEW_KEY = (20260000100002, 1, 2, "y")          # same year and cargo number as A, other key
NO_KEY = (20260000500005, 5, 5, None)


def air_frame(shipments, timestamp=NEW) -> pd.DataFrame:
    rows = []
    for shipment_id, cargo_id, position_id, key in shipments:
        row = frame("air", timestamp).iloc[0].to_dict()
        row.update(shipment_id=shipment_id, cargo_id=cargo_id, position_id=position_id, shipment_key=key)
        rows.append(row)
    return pd.DataFrame(rows).rename(columns={"source_manifest_timestamp": "status_timestamp"})


class AirHarness(Harness):
    def seed(self, shipments=()):
        self.reset()
        for shipment_id, cargo_id, position_id, key in shipments:
            self.cur.execute(
                f"INSERT INTO {TABLE} (shipment_id, cargo_id, position_id, shipment_key, "
                "source_manifest_timestamp) VALUES (%s, %s, %s, %s, %s)",
                (shipment_id, cargo_id, position_id, key, OLD))

    def air_load(self, shipments, dry_run=False):
        path = self.workdir / "air.xlsx"
        air_frame(shipments).to_excel(path, index=False)
        env = {**os.environ, "DB_HOST": str(self.workdir), "DB_PORT": "5432",
               "DB_NAME": "postgres", "DB_USER": "tester", "DB_PASSWORD": "unused"}
        command = [sys.executable, AIR_LOADER, "--air-file", str(path), "--initiated-by", "test", "--yes"]
        if dry_run:
            command.append("--dry-run")
        result = subprocess.run(command, cwd=self.workdir, env=env, capture_output=True, text=True)
        self.output, self.errors = result.stdout, result.stderr
        return result.returncode == 0

    def ids(self):
        self.cur.execute(f"SELECT shipment_id FROM {TABLE} ORDER BY 1")
        return [r[0] for r in self.cur.fetchall()]

    def runs(self):
        self.cur.execute("SELECT status, notes LIKE '%[DRY RUN]%' FROM metadata.etl_runs ORDER BY run_id")
        return self.cur.fetchall()


def reasons(errors: str) -> list[str]:
    """The numbered reason lines of a failure report, the part a real load and a dry run both print."""
    return [line.strip() for line in errors.splitlines() if line.strip()[:2] in tuple(f"{n}." for n in range(1, 10))]


def scenarios(h: AirHarness):
    a, b = A[0], B[0]

    h.seed([A, B])
    ok = h.air_load([A])
    real_reasons = reasons(h.errors)
    yield "air: a stored shipment missing from the file stops the load, nothing changes", (
        not ok and h.ids() == [a, b] and h.runs() == [("failed", False)])
    yield "air: the report names the shipment, its identity, the table and the match rule", (
        "no match in the new file" in h.errors and str(b) in h.errors and "cargo number 2" in h.errors
        and "booking year 2026" in h.errors and TABLE in h.errors
        and "booking year, the shipment_key and the cargo number" in h.errors
        and "no way to continue" in h.errors and "Traceback" not in h.errors)

    h.seed([A, B])
    ok = h.air_load([A], dry_run=True)
    yield "air: a dry run stops the same way and is recorded as failed", (
        not ok and h.runs() == [("failed", True)] and h.ids() == [a, b] and reasons(h.errors) == real_reasons)

    h.seed([A])
    ok = h.air_load([A_NEW_POSITION])
    yield "air: a new position with the same year, key and cargo number replaces the stored shipment", (
        ok and h.ids() == [A_NEW_POSITION[0]])

    h.seed([A])
    ok = h.air_load([A_NEW_KEY])
    yield "air: a new position and a new key cannot be matched: the load stops and says which part differs", (
        not ok and h.ids() == [a] and "only the shipment_key differs" in h.errors)

    h.seed([A])
    ok = h.air_load([A, NO_KEY])
    yield "air: a row without a shipment_key is not loaded and is listed", (
        ok and h.ids() == [a] and "NOT loaded" in h.output and str(NO_KEY[0]) in h.output)

    h.seed([NO_KEY])
    ok = h.air_load([A, NO_KEY])
    yield "air: a stored shipment whose new row has no key stops the load and says so", (
        not ok and h.ids() == [NO_KEY[0]] and "without a shipment_key" in h.errors)

    h.seed([A])
    ok = h.air_load([A, NO_KEY], dry_run=True)
    yield "air: a dry run lists rows without a key and changes nothing", (
        ok and h.ids() == [a] and "NOT loaded" in h.output and h.runs() == [("dry_run", True)])
    yield "air: a dry run says would delete and would insert, never deleted or inserted", (
        "would delete" in h.output and "would insert" in h.output
        and " deleted " not in h.output and " inserted " not in h.output)

    h.seed([A])
    ok = h.air_load([A])
    yield "air: a real load says deleted and inserted", (
        ok and "deleted 1" in h.output and "inserted 1" in h.output and "would" not in h.output)


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="shwx-air-match-test-"))
    harness = None
    try:
        harness = AirHarness(workdir)
        results = list(scenarios(harness))
    finally:
        if harness:
            harness.stop()
        shutil.rmtree(workdir, ignore_errors=True)
    for name, passed in results:
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
    print(f"{sum(p for _, p in results)}/{len(results)} passed")
    return 0 if all(p for _, p in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
