"""
File: test_ocean_load_replace.py

End-to-end scenarios for how run_phase02_ocean_fcl_lcl_load.py replaces a
shipment across the FCL and LCL fact tables (ADR 020).

The real loader is run, unmodified, against a throwaway PostgreSQL cluster
that this script creates in a temporary directory and deletes afterwards.
It never connects to shipping_worx: the loader is copied into the temporary
directory (so no project .env is found) and receives every DB_* variable
explicitly.

Needs PostgreSQL's initdb and pg_ctl on PATH.
Run: python3 test_ocean_load_replace.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd
import psycopg2

SCRIPTS = Path(__file__).resolve().parent
FCL, LCL = "fact.ocean_fcl_shipments", "fact.ocean_lcl_shipments"

INT_COLUMNS = [
    "cargo_id", "position_id", "job_type_id", "account_manager_id", "support_manager_id",
    "company_to_invoice_id", "shipper_id", "customer_id", "consignee_id", "feeder_load_port",
    "discharge_port", "final_destination", "status_code_id", "transshipment_port",
    "shipment_id", "container_code",
]
TEXT_COLUMNS = [
    "operations_group_code", "operations_branch_code", "mother_carrier_code",
    "mother_vessel_name", "mother_voyage_no", "shipment_key", "load_port_agent_code",
    "discharge_port_agent_code", "master_bl_no", "container_type",
]
TIME_COLUMNS = ["booking_date", "feeder_sail_date", "source_manifest_timestamp"]

# Synthetic shipments: (shipment_id, cargo_id, position_id[, shipment_key]).
# The key defaults to "x". None means an empty key.
A = (20260000100001, 1, 1)
B = (20260000200002, 2, 2)
BYSTANDER = (20260000900009, 9, 9)
A_NEW_POSITION = (20260000100002, 1, 2)          # same year, key and cargo number as A
A_NEW_KEY = (20260000100002, 1, 2, "y")          # same year and cargo number as A, other key and position
A_2025 = (20250000100001, 1, 1)                  # cargo number 1 of the year before
NO_KEY = (20260000500005, 5, 5, None)

OLD, NEW = "2026-01-01 07:00:00", "2026-02-01 07:00:00"


def frame(shipments, table, timestamp=NEW):
    """A loader input frame with one row per shipment, filled with dummy values."""
    rows = []
    for shipment_id, cargo_id, position_id, *key in shipments:
        row = {c: 1 for c in INT_COLUMNS}
        row.update({c: "x" for c in TEXT_COLUMNS})
        if key:
            row["shipment_key"] = key[0]
        row.update({c: timestamp for c in TIME_COLUMNS})
        row.update(shipment_id=shipment_id, cargo_id=cargo_id, position_id=position_id)
        row["container_count"] = 1 if table == FCL else 0.5
        if table == LCL:
            row["shipment_volume_cbm"] = 12.5
        rows.append(row)
    columns = INT_COLUMNS + TEXT_COLUMNS + TIME_COLUMNS + ["container_count"]
    if table == LCL:
        columns.append("shipment_volume_cbm")
    return pd.DataFrame(rows, columns=columns)


def schema_sql():
    def table(name, count_type, extra=""):
        cols = [f"{c} bigint" for c in INT_COLUMNS]
        cols += [f"{c} text" for c in TEXT_COLUMNS]
        cols += [f"{c} timestamp" for c in TIME_COLUMNS]
        cols.append(f"container_count {count_type}")
        return f"CREATE TABLE {name} ({', '.join(cols)}{extra});"

    return f"""
        CREATE SCHEMA fact;
        CREATE SCHEMA metadata;
        CREATE SCHEMA core;
        CREATE TABLE core.shipper (shipper_id bigint PRIMARY KEY);
        INSERT INTO core.shipper VALUES (1);
        {table(FCL, "integer", ", FOREIGN KEY (company_to_invoice_id) REFERENCES core.shipper(shipper_id)")}
        ALTER TABLE {FCL} ALTER COLUMN feeder_sail_date SET NOT NULL;
        {table(LCL, "numeric", ", shipment_volume_cbm numeric")}
        CREATE TABLE metadata.etl_runs (
            run_id serial PRIMARY KEY, initiated_by text, notes text,
            status text DEFAULT 'running', run_end_ts timestamp);
        CREATE TABLE metadata.etl_files (
            run_id integer, file_name text, file_datetime timestamp, shipment_type text,
            status text, row_count integer, processed_at timestamp);
    """


class Harness:
    def __init__(self, workdir: Path):
        self.workdir = workdir
        self.data = workdir / "pgdata"
        subprocess.run(["initdb", "-D", str(self.data), "-A", "trust", "-U", "tester", "-E", "UTF8"],
                       check=True, capture_output=True)
        subprocess.run(["pg_ctl", "-D", str(self.data), "-w", "-l", str(workdir / "pg.log"),
                        "-o", f"-k {workdir} -c listen_addresses=''", "start"],
                       check=True, capture_output=True)
        self.conn = psycopg2.connect(host=str(workdir), dbname="postgres", user="tester")
        self.conn.autocommit = True
        self.cur = self.conn.cursor()
        self.cur.execute(schema_sql())
        for name in ("run_phase02_ocean_fcl_lcl_load.py", "shipment_load_helpers.py", "script_help.py", "input_freshness.py"):
            shutil.copy(SCRIPTS / name, workdir / name)

    def stop(self):
        self.conn.close()
        subprocess.run(["pg_ctl", "-D", str(self.data), "-m", "fast", "-w", "stop"], capture_output=True)

    def seed(self, fcl=(), lcl=()):
        self.cur.execute(f"TRUNCATE {FCL}, {LCL}, metadata.etl_files, metadata.etl_runs")
        for table, shipments in ((FCL, fcl), (LCL, lcl)):
            df = frame(shipments, table, OLD)
            for row in df.astype(object).where(df.notna(), None).itertuples(index=False):
                marks = ", ".join(["%s"] * len(df.columns))
                self.cur.execute(f"INSERT INTO {table} ({', '.join(df.columns)}) VALUES ({marks})", tuple(row))

    def runs(self):
        """(status, notes ends with the dry-run marker) for every run, oldest first."""
        self.cur.execute("SELECT status, notes LIKE '%[DRY RUN]%' FROM metadata.etl_runs ORDER BY run_id")
        return self.cur.fetchall()

    def last_note(self):
        self.cur.execute("SELECT notes FROM metadata.etl_runs ORDER BY run_id DESC LIMIT 1")
        return self.cur.fetchone()[0]

    def file_rows(self):
        self.cur.execute("SELECT count(*) FROM metadata.etl_files")
        return self.cur.fetchone()[0]

    def load(self, fcl=(), lcl=(), fcl_ts=NEW, lcl_ts=NEW, dry_run=False, mutate=None):
        paths = {}
        for key, table, shipments, ts in (("fcl", FCL, fcl, fcl_ts), ("lcl", LCL, lcl, lcl_ts)):
            paths[key] = self.workdir / f"{key}.csv"
            df = frame(shipments, table, ts)
            if mutate:
                mutate(key, df)
            df.to_csv(paths[key], index=False)
        env = {**os.environ, "DB_HOST": str(self.workdir), "DB_PORT": "5432",
               "DB_NAME": "postgres", "DB_USER": "tester", "DB_PASSWORD": "unused"}
        command = [sys.executable, "run_phase02_ocean_fcl_lcl_load.py",
                   "--fcl-file", str(paths["fcl"]), "--lcl-file", str(paths["lcl"]),
                   "--initiated-by", "test", "--yes"]
        if dry_run:
            command.append("--dry-run")
        result = subprocess.run(command, cwd=self.workdir, env=env, capture_output=True, text=True)
        self.output = result.stdout
        self.errors = result.stderr
        return result.returncode == 0

    def ids(self, table):
        self.cur.execute(f"SELECT shipment_id FROM {table} ORDER BY 1")
        return [r[0] for r in self.cur.fetchall()]


def scenarios(h: Harness):
    a, b, z = A[0], B[0], BYSTANDER[0]
    other_identity = (A[0], 77, 77)  # same shipment_id as A, different cargo/position

    h.seed(fcl=[A, BYSTANDER])
    ok = h.load(fcl=[B, BYSTANDER], lcl=[A])
    yield "FCL to LCL: no row left behind in FCL", ok and h.ids(FCL) == [b, z] and h.ids(LCL) == [a]

    h.seed(lcl=[A, BYSTANDER])
    ok = h.load(fcl=[A], lcl=[B, BYSTANDER])
    yield "LCL to FCL: no row left behind in LCL", ok and h.ids(FCL) == [a] and h.ids(LCL) == [b, z]

    h.seed(fcl=[A], lcl=[A])
    ok = h.load(fcl=[A], lcl=[A])
    yield "mixed shipment keeps both halves on reload", ok and h.ids(FCL) == [a] and h.ids(LCL) == [a]

    h.seed(fcl=[A], lcl=[A])
    ok = h.load(fcl=[A], lcl=[B])
    yield "mixed to FCL only: LCL half is removed", ok and h.ids(FCL) == [a] and h.ids(LCL) == [b]

    h.seed()
    ok = h.load(fcl=[A], lcl=[A])
    yield "new mixed shipment is inserted into both", ok and h.ids(FCL) == [a] and h.ids(LCL) == [a]


    h.seed(lcl=[A])
    ok = h.load(fcl=[other_identity], lcl=[B])
    yield "collision with a row in the other table stops the run", not ok and h.ids(FCL) == [] and h.ids(LCL) == [a]

    h.seed()
    ok = h.load(fcl=[A], lcl=[other_identity])
    yield "collision between the two input files stops the run", not ok and h.ids(FCL) == [] and h.ids(LCL) == []

    h.seed(fcl=[A], lcl=[B])
    ok = h.load(fcl=[B], lcl=[A], lcl_ts="2025-06-01 07:00:00")
    yield "a stale LCL file leaves both tables unchanged", not ok and h.ids(FCL) == [a] and h.ids(LCL) == [b]

    # --- --dry-run (SHWX-00093) ---
    h.seed(fcl=[A, BYSTANDER], lcl=[B])
    ok = h.load(fcl=[B, BYSTANDER], lcl=[A], dry_run=True)
    yield "dry run changes no fact row", ok and h.ids(FCL) == [a, z] and h.ids(LCL) == [b]
    yield "dry run keeps its run record and no etl_files row", h.runs() == [("dry_run", True)] and h.file_rows() == 0
    yield "dry run reports what it would do", "would delete" in h.output and "would insert" in h.output and "DRY RUN" in h.output

    ok = h.load(fcl=[B, BYSTANDER], lcl=[A])
    yield "a real load right after a dry run commits", ok and h.ids(FCL) == [b, z] and h.ids(LCL) == [a] and h.file_rows() == 2

    h.seed(lcl=[A])
    ok = h.load(fcl=[other_identity], lcl=[B], dry_run=True)
    yield "a collision stops a dry run and it is recorded as failed", not ok and h.runs() == [("failed", True)] and h.ids(LCL) == [a]

    h.seed(fcl=[A], lcl=[B])
    ok = h.load(fcl=[B], lcl=[A], lcl_ts="2025-06-01 07:00:00", dry_run=True)
    yield "a stale file stops a dry run and it is recorded as failed", not ok and h.runs() == [("failed", True)] and h.ids(FCL) == [a]

    # --- readable failure reports (SHWX-00102) ---
    def unknown_shipper(key, df):
        if key == "fcl":
            df["company_to_invoice_id"] = 9407

    def empty_sail_date(key, df):
        if key == "fcl":
            df["feeder_sail_date"] = None

    h.seed()
    ok = h.load(fcl=[A], lcl=[B], mutate=unknown_shipper)
    yield "a missing reference value fails with a plain reason, no traceback", (
        not ok and "company_to_invoice_id" in h.errors and "9407" in h.errors
        and "core.shipper" in h.errors and "Traceback" not in h.errors
        and h.ids(FCL) == [] and h.ids(LCL) == [])
    yield "the reason is stored in the run record", h.runs()[-1][0] == "failed" and "9407" in h.last_note()

    ok = h.load(fcl=[A], lcl=[B], mutate=empty_sail_date)
    yield "an empty cell in a NOT NULL column is named", (
        not ok and "feeder_sail_date" in h.errors and "Traceback" not in h.errors)

    def both(key, df):
        unknown_shipper(key, df)
        empty_sail_date(key, df)

    ok = h.load(fcl=[A], lcl=[B], mutate=both)
    yield "several problems are reported together", (
        not ok and "1." in h.errors and "2." in h.errors
        and "company_to_invoice_id" in h.errors and "feeder_sail_date" in h.errors)

    h.seed(lcl=[A])
    ok = h.load(fcl=[other_identity], lcl=[B])
    yield "a collision fails with a plain reason, no traceback", not ok and "collision" in h.errors and "Traceback" not in h.errors

    # --- a stored shipment with no match stops the load; rows without a key are not loaded
    #     (SHWX-00105, ADR 020 section 7) ---
    def reasons(errors):
        """The numbered reason lines of a failure report: the part both a real load and a dry run print."""
        return [line.strip() for line in errors.splitlines() if line.strip()[:2] in tuple(f"{n}." for n in range(1, 10))]

    h.seed(fcl=[A, BYSTANDER], lcl=[B])
    ok = h.load(fcl=[A], lcl=[B])
    real_reasons = reasons(h.errors)
    yield "a stored shipment missing from both files stops the load, nothing changes", (
        not ok and h.ids(FCL) == [a, z] and h.ids(LCL) == [b] and h.runs() == [("failed", False)])
    yield "the report names the shipment, its identity, the table and the match rule", (
        "no match in the new file" in h.errors and str(z) in h.errors and "cargo number 9" in h.errors
        and "booking year 2026" in h.errors and "fact.ocean_fcl_shipments" in h.errors
        and "booking year, the shipment_key and the cargo number" in h.errors
        and "no way to continue" in h.errors and "Traceback" not in h.errors)

    h.seed(fcl=[A, BYSTANDER], lcl=[B])
    ok = h.load(fcl=[A], lcl=[B], dry_run=True)
    yield "a dry run stops the same way and is recorded as failed", (
        not ok and h.runs() == [("failed", True)] and h.ids(FCL) == [a, z]
        and reasons(h.errors) == real_reasons)

    h.seed(fcl=[A])
    ok = h.load(fcl=[A_NEW_POSITION], lcl=[B])
    yield "a shipment with a new position and the same year, key and cargo number replaces the stored one", (
        ok and h.ids(FCL) == [A_NEW_POSITION[0]] and h.ids(LCL) == [b])

    h.seed(fcl=[A])
    ok = h.load(fcl=[A_NEW_KEY], lcl=[B])
    yield "a new position and a new key cannot be matched: the load stops and says which part differs", (
        not ok and h.ids(FCL) == [a] and "same booking year and cargo number" in h.errors
        and "only the shipment_key differs" in h.errors)

    h.seed(fcl=[A_2025])
    ok = h.load(fcl=[A], lcl=[B])
    yield "a reused cargo number in a new booking year is not merged with the old shipment", (
        not ok and h.ids(FCL) == [A_2025[0]] and "only the booking year differs" in h.errors)

    h.seed(fcl=[A])
    ok = h.load(fcl=[A, NO_KEY], lcl=[B])
    yield "a row without a shipment_key is not loaded and is listed", (
        ok and h.ids(FCL) == [a] and "no shipment_key" in h.output and str(NO_KEY[0]) in h.output
        and "NOT loaded" in h.output and "not loaded" in h.output)

    h.seed(fcl=[NO_KEY])
    ok = h.load(fcl=[A, NO_KEY], lcl=[B])
    yield "a stored shipment whose new row has no key stops the load and says so", (
        not ok and h.ids(FCL) == [NO_KEY[0]] and "without a shipment_key" in h.errors)

    h.seed(fcl=[A], lcl=[B])
    ok = h.load(fcl=[A, NO_KEY], lcl=[B, NO_KEY], dry_run=True)
    yield "a dry run lists rows without a key and changes nothing", (
        ok and h.ids(FCL) == [a] and h.ids(LCL) == [b] and "NOT loaded" in h.output)


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="shwx-load-test-"))
    harness = None
    try:
        harness = Harness(workdir)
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
