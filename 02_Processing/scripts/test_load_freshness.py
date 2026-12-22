"""
File: test_load_freshness.py

End-to-end scenarios for the stale-file safeguard of both Phase 2 loaders
(ADR 021), in all three shipment modes: ocean FCL, ocean LCL and air.

The rule under test: a file from an earlier calendar day than what is
already loaded is rejected; a file from the same day is allowed, whatever
its time of day, as often as needed.

The real loaders are run, unmodified, against a throwaway PostgreSQL cluster
that this script creates in a temporary directory and deletes afterwards.
It never connects to shipping_worx: the loaders are copied into the temporary
directory (so no project .env is found) and receive every DB_* variable
explicitly.

Needs PostgreSQL's initdb and pg_ctl on PATH.
Run: python3 test_load_freshness.py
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
OCEAN_LOADER = "run_phase02_ocean_fcl_lcl_load.py"
AIR_LOADER = "run_phase02_air_load.py"

# mode -> (fact table, metadata.etl_files.shipment_type, shipment_id)
MODES = {
    "ocean FCL": ("fact.ocean_fcl_shipments", "ocean_fcl", 20260000100001),
    "ocean LCL": ("fact.ocean_lcl_shipments", "ocean_lcl", 20260000200002),
    "air": ("fact.air_shipments", "air", 20260000300003),
}

# The union of the columns both loaders write, grouped by type.
INT_COLUMNS = [
    "cargo_id", "position_id", "job_type_id", "account_manager_id", "support_manager_id",
    "company_to_invoice_id", "shipper_id", "customer_id", "consignee_id", "feeder_load_port",
    "discharge_port", "final_destination", "status_code_id", "transshipment_port",
    "shipment_id", "container_code", "departure_airport", "arrival_airport", "piece_count",
]
TEXT_COLUMNS = [
    "operations_group_code", "operations_branch_code", "mother_carrier_code",
    "mother_vessel_name", "mother_voyage_no", "shipment_key", "load_port_agent_code",
    "discharge_port_agent_code", "master_bl_no", "container_type",
    "master_awb_no", "flight_number",
]
TIME_COLUMNS = [
    "booking_date", "feeder_sail_date", "departure_date", "arrival_date",
    "source_manifest_timestamp",
]
NUMERIC_COLUMNS = ["container_count", "shipment_volume_cbm", "gross_weight_kg"]

LOADED = "2026-03-10 12:00:00"  # what is already in the database in most scenarios

# (description, incoming file timestamp, must the load be accepted?)
CASES = [
    ("next day", "2026-03-11 08:00:00", True),
    ("same day, later time", "2026-03-10 18:00:00", True),
    ("same day, same time", LOADED, True),
    ("same day, earlier time", "2026-03-10 09:00:00", True),
    ("same day, first minute", "2026-03-10 00:00:00", True),
    ("previous day, last minute", "2026-03-09 23:59:00", False),
    ("a month older", "2026-02-10 12:00:00", False),
]


def schema_sql() -> str:
    cols = [f"{c} bigint" for c in INT_COLUMNS]
    cols += [f"{c} text" for c in TEXT_COLUMNS]
    cols += [f"{c} timestamp" for c in TIME_COLUMNS]
    cols += [f"{c} numeric" for c in NUMERIC_COLUMNS]
    body = ", ".join(cols)
    tables = "".join(f"CREATE TABLE {table} ({body});" for table, _, _ in MODES.values())
    return f"""
        CREATE SCHEMA fact;
        CREATE SCHEMA metadata;
        {tables}
        CREATE TABLE metadata.etl_runs (
            run_id serial PRIMARY KEY, initiated_by text, notes text,
            status text DEFAULT 'running', run_end_ts timestamp);
        CREATE TABLE metadata.etl_files (
            run_id integer, file_name text, file_datetime timestamp, shipment_type text,
            status text, row_count integer, processed_at timestamp);
    """


def frame(mode: str, timestamp: str) -> pd.DataFrame:
    """A one-row loader input for the given mode, filled with dummy values."""
    row = {c: 1 for c in INT_COLUMNS + NUMERIC_COLUMNS}
    row.update({c: "x" for c in TEXT_COLUMNS})
    row.update({c: timestamp for c in TIME_COLUMNS})
    row["shipment_id"] = MODES[mode][2]
    return pd.DataFrame([row])


class Harness:
    def __init__(self, workdir: Path):
        self.workdir = workdir
        self.data = workdir / "pgdata"
        self.conn = None
        subprocess.run(["initdb", "-D", str(self.data), "-A", "trust", "-U", "tester", "-E", "UTF8"],
                       check=True, capture_output=True)
        subprocess.run(["pg_ctl", "-D", str(self.data), "-w", "-l", str(workdir / "pg.log"),
                        "-o", f"-k {workdir} -c listen_addresses=''", "start"],
                       check=True, capture_output=True)
        self.conn = psycopg2.connect(host=str(workdir), dbname="postgres", user="tester")
        self.conn.autocommit = True
        self.cur = self.conn.cursor()
        self.cur.execute(schema_sql())
        for name in (OCEAN_LOADER, AIR_LOADER, "shipment_load_helpers.py", "script_help.py", "input_freshness.py"):
            shutil.copy(SCRIPTS / name, workdir / name)

    def stop(self):
        if self.conn:
            self.conn.close()
        subprocess.run(["pg_ctl", "-D", str(self.data), "-m", "fast", "-w", "stop"], capture_output=True)

    def reset(self):
        tables = ", ".join(table for table, _, _ in MODES.values())
        self.cur.execute(f"TRUNCATE {tables}, metadata.etl_files, metadata.etl_runs")

    def seed_fact(self, mode: str, timestamp: str):
        table, _, shipment_id = MODES[mode]
        self.cur.execute(
            f"INSERT INTO {table} (shipment_id, cargo_id, position_id, source_manifest_timestamp) "
            "VALUES (%s, 1, 1, %s)", (shipment_id, timestamp))

    def seed_history(self, mode: str, timestamp: str):
        self.cur.execute(
            "INSERT INTO metadata.etl_files (file_datetime, shipment_type, status) "
            "VALUES (%s, %s, 'success')", (timestamp, MODES[mode][1]))

    def load(self, mode: str, timestamp: str):
        """
        Runs the real loader with a file for `mode` stamped `timestamp`.
        The ocean loader always takes a pair; the other half of the pair
        is stamped far in the future so that only `mode` decides the result.
        Returns (accepted, rejected_as_stale).
        """
        if mode == "air":
            path = self.workdir / "air.xlsx"
            air = frame(mode, timestamp).rename(columns={"source_manifest_timestamp": "status_timestamp"})
            air.to_excel(path, index=False)
            command = [AIR_LOADER, "--air-file", str(path)]
        else:
            paths = {}
            for name in ("ocean FCL", "ocean LCL"):
                paths[name] = self.workdir / f"{MODES[name][1]}.csv"
                stamp = timestamp if name == mode else "2030-01-01 00:00:00"
                frame(name, stamp).to_csv(paths[name], index=False)
            command = [OCEAN_LOADER, "--fcl-file", str(paths["ocean FCL"]),
                       "--lcl-file", str(paths["ocean LCL"])]
        env = {**os.environ, "DB_HOST": str(self.workdir), "DB_PORT": "5432",
               "DB_NAME": "postgres", "DB_USER": "tester", "DB_PASSWORD": "unused"}
        result = subprocess.run([sys.executable, *command, "--initiated-by", "test", "--yes"],
                                cwd=self.workdir, env=env, capture_output=True, text=True)
        return result.returncode == 0, "from an earlier day than" in result.stderr

    def stored(self, mode: str):
        self.cur.execute(f"SELECT source_manifest_timestamp::text FROM {MODES[mode][0]}")
        return [r[0] for r in self.cur.fetchall()]


def scenarios(h: Harness):
    for mode in MODES:
        h.reset()
        accepted, _ = h.load(mode, LOADED)
        yield f"{mode}: first load into an empty table is allowed", accepted and h.stored(mode) == [LOADED]

        for description, incoming, must_accept in CASES:
            h.reset()
            h.seed_fact(mode, LOADED)
            accepted, stale = h.load(mode, incoming)
            if must_accept:
                yield f"{mode}: {description} is allowed", accepted and h.stored(mode) == [incoming]
            else:
                yield f"{mode}: {description} is rejected, data unchanged", stale and h.stored(mode) == [LOADED]

        h.reset()
        runs = [h.load(mode, t)[0] for t in (LOADED, "2026-03-10 18:00:00", "2026-03-10 09:00:00", LOADED)]
        yield f"{mode}: four runs on one day in any order, still one row", all(runs) and h.stored(mode) == [LOADED]

        # Second tier of the floor: the load history, with an empty fact table.
        h.reset()
        h.seed_history(mode, LOADED)
        _, stale = h.load(mode, "2026-03-09 23:59:00")
        yield f"{mode}: previous day is rejected on load history alone", stale and h.stored(mode) == []

        h.reset()
        h.seed_history(mode, LOADED)
        accepted, _ = h.load(mode, "2026-03-10 09:00:00")
        yield f"{mode}: same day is allowed on load history alone", accepted


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="shwx-freshness-test-"))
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
