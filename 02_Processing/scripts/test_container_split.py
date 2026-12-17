"""
File: test_container_split.py
Standalone, manual test script for split_fcl_lcl() / _decoy_cbm()
(container_split.py). NOT part of the regular pipeline, NOT registered
anywhere -- matches test_shipment_load_safety.py's existing pattern in
this codebase (assert-based scenarios, printed state, run by hand).

No database connection needed -- container_split.py is a pure
transform, so every scenario below is plain Python values in, SplitRow
list out.

Run with: python3 test_container_split.py
"""

from container_split import (
    split_fcl_lcl, _decoy_cbm, _size_correct, UnknownContainerTypeError, CONTAINER_CBM_RANGES,
)
from run_phase02_ocean_fcl_lcl_split import CONTAINER_CODE_MAP

SHIPMENT_ID = 20260104700001  # arbitrary, matches ADR 016's shipment_id shape


def show(rows):
    for r in rows:
        size_display = r.size_column if r.size_column is not None else "(none)"
        print(
            f"    is_lcl={r.is_lcl!s:5}  {size_display:16}  count={r.count:<6}  "
            f"container_type={r.container_type!r:8}  shipment_volume={r.shipment_volume}"
        )


print("=" * 70)
print("SCENARIO 1 -- no-visibility (container_type is None, both counts 0)")
print("=" * 70)
rows = split_fcl_lcl(SHIPMENT_ID, None, 0.0, 0.0)
assert len(rows) == 1, "FAILED -- expected exactly 1 row"
r = rows[0]
assert r.is_lcl is True
assert r.size_column is None, "FAILED -- no-visibility row must not fabricate a size"
assert r.container_type is None
assert r.container_code is None
assert r.shipment_volume is None
show(rows)
print("PASSED\n")


print("=" * 70)
print("SCENARIO 2 -- pure FCL, one size only (20ft=2, 40ft=0)")
print("=" * 70)
rows = split_fcl_lcl(SHIPMENT_ID, "22G0", 2.0, 0.0)
assert len(rows) == 1, f"FAILED -- expected 1 row, got {len(rows)}"
r = rows[0]
assert r.is_lcl is False
assert r.size_column == "20_ft_container"
assert r.count == 2.0
assert r.container_type == "22G0", "FAILED -- already size-correct, should pass through unchanged"
assert r.shipment_volume is None, "FAILED -- FCL rows must never carry a decoy volume"
show(rows)
print("PASSED\n")


print("=" * 70)
print("SCENARIO 3 -- pure LCL, one size only (20ft=0.34, 40ft=0)")
print("=" * 70)
rows = split_fcl_lcl(SHIPMENT_ID, "22G0", 0.34, 0.0)
assert len(rows) == 1, f"FAILED -- expected 1 row, got {len(rows)}"
r = rows[0]
assert r.is_lcl is True
assert r.size_column == "20_ft_container"
assert r.count == 0.34
assert r.shipment_volume is not None
assert 0.34 * 25.0 <= r.shipment_volume <= 0.34 * 28.0, "FAILED -- decoy volume outside 22G0's sourced range"
show(rows)
print("PASSED\n")


print("=" * 70)
print("SCENARIO 4 -- mixed, SAME size (20ft=1.34): 1 FCL row + 1 LCL row, no contamination")
print("=" * 70)
rows = split_fcl_lcl(SHIPMENT_ID, "22G0", 1.34, 0.0)
assert len(rows) == 2, f"FAILED -- expected 2 rows, got {len(rows)}"
fcl_rows = [r for r in rows if not r.is_lcl]
lcl_rows = [r for r in rows if r.is_lcl]
assert len(fcl_rows) == 1 and fcl_rows[0].count == 1.0
assert len(lcl_rows) == 1 and lcl_rows[0].count == 0.34
# Neither row mentions the 40ft column at all -- this is the structural
# fix for the row-contamination bug an earlier draft had (copying the
# whole source row would have leaked 40ft's raw value into both rows).
assert all(r.size_column == "20_ft_container" for r in rows)
show(rows)
print("PASSED\n")


print("=" * 70)
print("SCENARIO 5 -- mixed, DIFFERENT sizes (20ft=1, 40ft=0.5): FCL(20ft) + LCL(40ft)")
print("=" * 70)
rows = split_fcl_lcl(SHIPMENT_ID, "42G0", 1.0, 0.5)
assert len(rows) == 2, f"FAILED -- expected 2 rows, got {len(rows)}"
fcl = next(r for r in rows if not r.is_lcl)
lcl = next(r for r in rows if r.is_lcl)
assert fcl.size_column == "20_ft_container" and fcl.count == 1.0
assert lcl.size_column == "40_ft_container" and lcl.count == 0.5
# The source row's raw container_type ("42G0") describes the 40ft
# bucket -- the 20ft bucket must NOT inherit it verbatim.
assert fcl.container_type == "22G0", f"FAILED -- 20ft bucket should be size-corrected to 22G0, got {fcl.container_type!r}"
assert lcl.container_type == "42G0", f"FAILED -- 40ft bucket already matches, should stay 42G0, got {lcl.container_type!r}"
show(rows)
print("PASSED\n")


print("=" * 70)
print("SCENARIO 6 -- full stress case, BOTH sizes BOTH whole+fractional")
print("=" * 70)
print("    (20ft=1.34, 40ft=2.5 -> 4 rows: FCL 20ft=1, LCL 20ft=0.34, FCL 40ft=2, LCL 40ft=0.5)")
rows = split_fcl_lcl(SHIPMENT_ID, "45G0", 1.34, 2.5)
assert len(rows) == 4, f"FAILED -- expected 4 rows, got {len(rows)}"
by_key = {(r.is_lcl, r.size_column): r for r in rows}
assert by_key[(False, "20_ft_container")].count == 1.0
assert by_key[(True, "20_ft_container")].count == 0.34
assert by_key[(False, "40_ft_container")].count == 2.0
assert by_key[(True, "40_ft_container")].count == 0.5
# "45G0" (40ft GP High Cube) is already 40ft-shaped -- the 40ft rows
# keep it. The 20ft rows must be size-corrected to "25G0" (20ft GP
# High Cube), never left as the raw "45G0".
assert by_key[(False, "20_ft_container")].container_type == "25G0"
assert by_key[(True, "20_ft_container")].container_type == "25G0"
assert by_key[(False, "40_ft_container")].container_type == "45G0"
assert by_key[(True, "40_ft_container")].container_type == "45G0"
show(rows)
print("PASSED\n")


print("=" * 70)
print("SCENARIO 7 -- determinism: same inputs, same decoy volume, every time")
print("=" * 70)
v1 = _decoy_cbm(SHIPMENT_ID, "22R1", 0.5)
v2 = _decoy_cbm(SHIPMENT_ID, "22R1", 0.5)
v3 = _decoy_cbm(SHIPMENT_ID, "22R1", 0.5)
assert v1 == v2 == v3, f"FAILED -- decoy volume not deterministic: {v1}, {v2}, {v3}"
# A different shipment_id must (almost certainly) get a different decoy,
# confirming the seed actually depends on shipment_id, not just fraction.
v4 = _decoy_cbm(SHIPMENT_ID + 1, "22R1", 0.5)
assert v4 != v1, "FAILED -- different shipment_id produced the same decoy (seed not varying)"
print(f"    shipment {SHIPMENT_ID}:     {v1} (repeated 3x, identical)")
print(f"    shipment {SHIPMENT_ID + 1}: {v4} (different shipment -> different decoy)")
print("PASSED\n")


print("=" * 70)
print("SCENARIO 8 -- unknown container_type hard-fails, does not silently guess")
print("=" * 70)
try:
    split_fcl_lcl(SHIPMENT_ID, "99Z9", 0.5, 0.0)
    raise AssertionError("FAILED -- expected UnknownContainerTypeError, nothing was raised")
except UnknownContainerTypeError as exc:
    print(f"    Correctly raised: {exc}")
print("PASSED\n")


print("=" * 70)
print("SCENARIO 9 -- real-world collision case (2026-09-29): both buckets")
print("populated, ONE shared container_type -- must resolve to DIFFERENT")
print("container_types per bucket, not collide on the fact table's PK")
print("=" * 70)
# Exactly the shape that produced a live PK collision on
# fact.ocean_fcl_shipments (shipment_id, container_code) before this
# fix: shipment_id 20261109109441, twenty_ft_container=1.0,
# forty_ft_container=2.0, container_type="42G0" (a 40ft code) shared
# across both buckets in the source row.
rows = split_fcl_lcl(20261109109441, "42G0", 1.0, 2.0)
assert len(rows) == 2, f"FAILED -- expected 2 FCL rows, got {len(rows)}"
twenty = next(r for r in rows if r.size_column == "20_ft_container")
forty = next(r for r in rows if r.size_column == "40_ft_container")
assert twenty.container_type == "22G0", f"FAILED -- 20ft bucket must be size-corrected, got {twenty.container_type!r}"
assert forty.container_type == "42G0", f"FAILED -- 40ft bucket already matches, got {forty.container_type!r}"
assert twenty.container_type != forty.container_type, (
    "FAILED -- both buckets resolved to the same container_type, which is "
    "exactly the bug that caused the live PK collision this scenario guards against"
)
show(rows)
print("PASSED\n")


print("=" * 70)
print("SCENARIO 10 -- 40ft reefer type on a 20ft bucket resolves to 22R1")
print("=" * 70)
# Swapping only the size digit of "45R1" gives "25R1", which this pipeline
# does not use. Confirmed mapping (2026-12-01): 20ft reefer = "22R1".
assert _size_correct("45R1", "2") == "22R1", "FAILED -- 20ft reefer must resolve to 22R1"
rows = split_fcl_lcl(SHIPMENT_ID, "45R1", 1.5, 1.0)
twenty = [r for r in rows if r.size_column == "20_ft_container"]
forty = [r for r in rows if r.size_column == "40_ft_container"]
assert len(twenty) == 2 and all(r.container_type == "22R1" for r in twenty)
assert len(forty) == 1 and forty[0].container_type == "45R1"
lcl = next(r for r in twenty if r.is_lcl)
assert 0.5 * 22.0 <= lcl.shipment_volume <= 0.5 * 24.0, "FAILED -- volume outside 22R1's range"
show(rows)
print("PASSED\n")


print("=" * 70)
print("SCENARIO 11 -- decoy volume ranges per container type")
print("=" * 70)
# Confirmed 2026-12-01: for each type, the range with the lower start.
expected_ranges = {
    "22G0": (25.0, 28.0), "25G0": (26.0, 30.0), "22R1": (22.0, 24.0),
    "42G0": (54.0, 58.0), "45G0": (60.0, 65.0), "45R1": (54.0, 59.0),
    "42R1": (48.0, 52.0),
}
for container_type, (low, high) in expected_ranges.items():
    volumes = [_decoy_cbm(SHIPMENT_ID + n, container_type, 1.0) for n in range(500)]
    assert low <= min(volumes) and max(volumes) <= high, f"FAILED -- {container_type} outside {low}-{high}"
    print(f"    {container_type}: {min(volumes)} .. {max(volumes)}  (range {low}-{high})")
assert set(expected_ranges) == set(CONTAINER_CBM_RANGES), "FAILED -- a range is untested or missing"
# A high cube box is taller than the standard box of the same length and
# class, so both ends of its range must sit higher.
for high_cube, standard in (("25G0", "22G0"), ("45G0", "42G0"), ("45R1", "42R1")):
    assert all(a > b for a, b in zip(CONTAINER_CBM_RANGES[high_cube], CONTAINER_CBM_RANGES[standard])), (
        f"FAILED -- {high_cube} must hold more than {standard}"
    )
print("PASSED\n")


print("=" * 70)
print("SCENARIO 12 -- 22R1 on a 40ft count resolves to 42R1 and is accepted")
print("=" * 70)
rows = split_fcl_lcl(SHIPMENT_ID, "22R1", 0.0, 1.5)
assert len(rows) == 2 and all(r.container_type == "42R1" for r in rows)
lcl = next(r for r in rows if r.is_lcl)
assert 0.5 * 48.0 <= lcl.shipment_volume <= 0.5 * 52.0, "FAILED -- volume outside 42R1's range"
show(rows)
print("PASSED\n")


print("=" * 70)
print("SCENARIO 13 -- unknown code stops the split on whole AND part containers")
print("=" * 70)
for twenty_ft, forty_ft in ((2.0, 0.0), (0.0, 3.0), (0.5, 0.0), (1.0, 1.0)):
    try:
        split_fcl_lcl(SHIPMENT_ID, "99Z9", twenty_ft, forty_ft)
        raise AssertionError(f"FAILED -- nothing raised for counts {twenty_ft}, {forty_ft}")
    except UnknownContainerTypeError as exc:
        print(f"    counts {twenty_ft}, {forty_ft}: {exc}")
print("PASSED\n")


print("=" * 70)
print("SCENARIO 14 -- every accepted type has a container_code, and the reverse")
print("=" * 70)
assert set(CONTAINER_CODE_MAP) == set(CONTAINER_CBM_RANGES), (
    f"FAILED -- maps differ: {set(CONTAINER_CODE_MAP) ^ set(CONTAINER_CBM_RANGES)}"
)
assert CONTAINER_CODE_MAP["42R1"] == 4432
print(f"    {len(CONTAINER_CODE_MAP)} types in both maps")
print("PASSED\n")


print("All 14 scenarios passed.")
