"""
File: test_shipment_load_safety.py

Scenarios for check_shipment_load_safety() (shipment_load_helpers.py), the
shipment_id collision check of ADR 016 that both loaders call before they
write anything.

The checks run against a throwaway PostgreSQL cluster that this script
creates in a temporary directory and deletes afterwards. It never connects
to shipping_worx and needs no password.

Needs PostgreSQL's initdb and pg_ctl on PATH.
Run: python3 test_shipment_load_safety.py
"""

import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

import psycopg2

from shipment_load_helpers import LoadDecision, check_shipment_load_safety

# Every table the loaders pass to the helper.
TABLES = ["fact.ocean_fcl_shipments", "fact.ocean_lcl_shipments", "fact.air_shipments"]

SHIPMENT_ID, CARGO_ID, POSITION_ID = 20260004700001, 47, 1
OTHER_SHIPMENT_ID = 20260004800001


@contextmanager
def throwaway_cursor():
    """Yields a cursor on a temporary, socket-only PostgreSQL cluster."""
    workdir = Path(tempfile.mkdtemp(prefix="shwx-safety-test-"))
    data = workdir / "pgdata"
    started = False
    conn = None
    try:
        subprocess.run(["initdb", "-D", str(data), "-A", "trust", "-U", "tester", "-E", "UTF8"],
                       check=True, capture_output=True)
        subprocess.run(["pg_ctl", "-D", str(data), "-w", "-l", str(workdir / "pg.log"),
                        "-o", f"-k {workdir} -c listen_addresses=''", "start"],
                       check=True, capture_output=True)
        started = True
        conn = psycopg2.connect(host=str(workdir), dbname="postgres", user="tester")
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("CREATE SCHEMA fact")
            for table in TABLES:
                cur.execute(f"CREATE TABLE {table} (shipment_id bigint, cargo_id integer, position_id integer)")
            yield cur
    finally:
        if conn:
            conn.close()
        if started:
            subprocess.run(["pg_ctl", "-D", str(data), "-m", "fast", "-w", "stop"], capture_output=True)
        shutil.rmtree(workdir, ignore_errors=True)


def scenarios(cur):
    """Yields (description, passed) for each scenario, on each table."""
    for table in TABLES:
        def seed(rows):
            cur.execute(f"TRUNCATE {table}")
            for row in rows:
                cur.execute(f"INSERT INTO {table} VALUES (%s, %s, %s)", row)

        def decide(shipment_id=SHIPMENT_ID, cargo_id=CARGO_ID, position_id=POSITION_ID):
            return check_shipment_load_safety(cur, table, shipment_id, cargo_id, position_id)

        def stored():
            cur.execute(f"SELECT shipment_id, cargo_id, position_id FROM {table} ORDER BY 1, 2, 3")
            return cur.fetchall()

        original = (SHIPMENT_ID, CARGO_ID, POSITION_ID)

        seed([])
        yield f"{table}: empty table -> insert", decide() == LoadDecision.INSERT

        seed([(OTHER_SHIPMENT_ID, 48, 1)])
        yield f"{table}: only other shipments stored -> insert", decide() == LoadDecision.INSERT

        seed([original])
        yield f"{table}: same id, same cargo and position -> safe update", decide() == LoadDecision.SAFE_UPDATE

        seed([original, original])
        yield f"{table}: several rows of the same shipment -> safe update", decide() == LoadDecision.SAFE_UPDATE

        seed([original])
        yield f"{table}: same id, different cargo -> collision", decide(cargo_id=99) == LoadDecision.COLLISION

        seed([original])
        yield f"{table}: same id, different position -> collision", decide(position_id=2) == LoadDecision.COLLISION

        seed([original])
        decide(cargo_id=99, position_id=2)
        yield f"{table}: the check itself writes nothing", stored() == [original]


def main() -> int:
    with throwaway_cursor() as cur:
        results = list(scenarios(cur))
    for name, passed in results:
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
    print(f"{sum(p for _, p in results)}/{len(results)} passed")
    return 0 if all(p for _, p in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
