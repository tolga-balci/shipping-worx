"""
File: test_shipment_load_safety.py
Standalone, manual test script for check_shipment_load_safety()
(shipment_load_helpers.py), run against scratch.shipment_load_test
(2026-09-18) -- a throwaway table, NOT the real fact table, which
doesn't exist yet. This script is NOT part of the regular pipeline, is
NOT registered anywhere, and should be deleted/archived once the real
load script exists with its own proper test suite -- see ADR 016's
Load-time collision detection note for the design this proves out.

Requires: pip install psycopg2-binary (if not already installed --
this is the first place this project connects to PostgreSQL directly
from Python, rather than through psql or the MCP postgres tool).

FILL IN YOUR OWN CONNECTION DETAILS BELOW before running.

Exercises the three real scenarios from ADR 016's Load-time collision
detection note:
  1. First insert -- no existing row.
  2. Legitimate re-load -- same shipment_id AND same (cargo_id,
     position_id), simulating a re-run where some other field changed.
  3. Genuine collision -- same shipment_id, DIFFERENT (cargo_id,
     position_id) -- must be detected, and must NOT write anything.

Each scenario asserts the expected LoadDecision and prints the table's
actual state after, so a human reader can confirm both the decision
logic AND the resulting data are correct, not just that no exception
was raised.
"""

import psycopg2

from shipment_load_helpers import check_shipment_load_safety, LoadDecision

# --------------------------------------------------------------------
# FILL IN: adjust to match your local setup.
# --------------------------------------------------------------------
conn = psycopg2.connect(
    host="localhost",
    port=5432,
    dbname="shipping_worx",
    user="postgres",
    password="<YOUR PASSWORD HERE>",
)
conn.autocommit = True
cur = conn.cursor()

TABLE = "scratch.shipment_load_test"


def reset_table() -> None:
    cur.execute(f"TRUNCATE {TABLE}")


def show_rows() -> None:
    cur.execute(
        f"SELECT shipment_id, cargo_id, position_id, some_value FROM {TABLE} ORDER BY shipment_id"
    )
    for row in cur.fetchall():
        print("   ", row)


print("=" * 70)
print("SCENARIO 1 -- first insert (no existing row)")
print("=" * 70)
reset_table()
decision = check_shipment_load_safety(
    cur, TABLE, shipment_id=20260104700001, cargo_id=47, position_id=1
)
print("Decision:", decision)
assert decision == LoadDecision.INSERT, "FAILED -- expected INSERT"
cur.execute(
    f"INSERT INTO {TABLE} (shipment_id, cargo_id, position_id, booking_date, some_value) "
    f"VALUES (%s, %s, %s, %s, %s)",
    (20260104700001, 47, 1, "2026-01-04", "original"),
)
print("Table state after insert:")
show_rows()
print("PASSED\n")

print("=" * 70)
print("SCENARIO 2 -- legitimate re-load (same shipment_id, same cargo_id/position_id)")
print("=" * 70)
decision = check_shipment_load_safety(
    cur, TABLE, shipment_id=20260104700001, cargo_id=47, position_id=1
)
print("Decision:", decision)
assert decision == LoadDecision.SAFE_UPDATE, "FAILED -- expected SAFE_UPDATE"
cur.execute(f"UPDATE {TABLE} SET some_value = %s WHERE shipment_id = %s", ("updated", 20260104700001))
print("Table state after update:")
show_rows()
print("PASSED\n")

print("=" * 70)
print("SCENARIO 3 -- genuine collision (same shipment_id, DIFFERENT cargo_id/position_id)")
print("=" * 70)
decision = check_shipment_load_safety(
    cur, TABLE, shipment_id=20260104700001, cargo_id=99, position_id=2
)
print("Decision:", decision)
assert decision == LoadDecision.COLLISION, "FAILED -- expected COLLISION"
print("Correctly detected as a collision -- NOT writing. Table state unchanged:")
show_rows()
print("PASSED\n")

print("All 3 scenarios passed.")
cur.close()
conn.close()
