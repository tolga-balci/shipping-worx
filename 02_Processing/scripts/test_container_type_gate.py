"""Scenarios for container_type_gate.py. Run: python3 test_container_type_gate.py"""

import pandas as pd

from container_type_gate import ContainerTypeMissingError, enforce_container_type_present


def frame(cargo=7526, position=6967, booked="2026-07-25", twenty=0, forty=1, ctype=None):
    return pd.DataFrame([{
        "YUK NO": cargo, "POZISYON NO": position, "ACILIS_TARIHI": booked,
        "20 KONTEYNER ADEDI": twenty, "40 KONTEYNER ADEDI": forty,
        "KONTEYNER TIPI": ctype, "Source_Manifest_File": "example.XLS",
    }])


def stops(df):
    try:
        enforce_container_type_present(df)
    except ContainerTypeMissingError:
        return True
    return False


scenarios = [
    ("known exception 7526 passes", frame(), False),
    ("known exception 7527 passes", frame(7527, 7173), False),
    ("known exception 7528 passes", frame(7528, 6974), False),
    ("new shipment, 40ft, no type stops", frame(9999, 1), True),
    ("new shipment, 20ft, no type stops", frame(9999, 1, twenty=1, forty=0), True),
    ("fractional count, no type stops", frame(9999, 1, forty=0.25), True),
    ("same ids in another year stops", frame(booked="2027-07-25"), True),
    ("same cargo, other position stops", frame(position=1), True),
    ("missing booking date stops", frame(booked=None), True),
    ("empty-string type stops", frame(9999, 1, ctype=""), True),
    ("whitespace type stops", frame(9999, 1, ctype="   "), True),
    ("known exception with empty-string type passes", frame(ctype=""), False),
    ("count with type passes", frame(9999, 1, ctype="HIGH CUBE"), False),
    ("no count, no type passes", frame(9999, 1, forty=0), False),
    ("one bad row among exceptions stops", pd.concat([frame(), frame(9999, 1)]), True),
]

failed = 0
for name, df, expected in scenarios:
    ok = stops(df) == expected
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
print(f"{len(scenarios) - failed}/{len(scenarios)} passed")
raise SystemExit(1 if failed else 0)
