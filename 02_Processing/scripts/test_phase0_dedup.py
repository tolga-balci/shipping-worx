"""
File: test_phase0_dedup.py
Layer: 02_Processing / Test
Responsibility: prove that Phase 0 deduplicates on booking year + cargo number
                (YUK NO) and not on the cargo number alone (SHWX-00109, ADR 022).

Plain Python, no database, no real files. Small tables are pushed through
DataAggregatorAndDeduplicator.assemble_and_finalize(), the same function the
ocean and air runners call.

Run: python3 test_phase0_dedup.py
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from data_aggregator import DataAggregatorAndDeduplicator  # noqa: E402
from transform_engine import PipelineValidationError  # noqa: E402

failures = []


def check(condition: bool, label: str) -> None:
    print(("PASS  " if condition else "FAIL  ") + label)
    if not condition:
        failures.append(label)


COLUMNS = ["YUK NO", "ACILIS_TARIHI", "KARSI POZISYON NO", "NOTE", "OPERASYON GRUP KODU", "OPERASYON SUBE KODU"]


def record(file_name: str, rows: list[tuple]) -> dict:
    """One manifest entry: rows are (cargo, booking date, shipment_key, note)."""
    frame = pd.DataFrame([(c, d, k, n, "G", 1) for c, d, k, n in rows], columns=COLUMNS)
    return {"FileName": file_name, "HasError": False, "ErrorMessage": "", "InvokeValue": frame}


def run(manifest: list[dict]) -> pd.DataFrame:
    return DataAggregatorAndDeduplicator.assemble_and_finalize(
        manifest, expected_columns=COLUMNS, integer_cols=["YUK NO"],
        date_cols=["ACILIS_TARIHI"], float_cols=[],
    )


OLD_FILE, NEW_FILE = "01092026_0900_aaaa1.xls", "17122026_0701_bbbb2.xls"

# 1. The same cargo number in two booking years is two shipments.
out = run([
    record(OLD_FILE, [(1503, "2025-09-04", "K-A", "2025 shipment")]),
    record(NEW_FILE, [(1503, "2026-11-20", "K-B", "2026 shipment")]),
])
check(len(out) == 2 and set(out["NOTE"]) == {"2025 shipment", "2026 shipment"},
      "same cargo number, two booking years: both shipments stay")

# 2. The same cargo and year in two files is one shipment: the newest file wins.
out = run([
    record(OLD_FILE, [(2000, "2026-03-02", "K-A", "old version")]),
    record(NEW_FILE, [(2000, "2026-03-02", "K-A", "new version")]),
])
check(len(out) == 1 and out["NOTE"].iloc[0] == "new version",
      "same cargo number and year in two files: newest file wins")

# 3. A shipment_key that changed between exports must not create a second record.
out = run([
    record(OLD_FILE, [(2100, "2026-03-02", "K-OLD", "old version")]),
    record(NEW_FILE, [(2100, "2026-03-02", "K-NEW", "new version")]),
])
check(len(out) == 1 and out["NOTE"].iloc[0] == "new version",
      "shipment_key changed between exports: still one shipment, newest wins")

# 4. The booking year comes from the date, whatever the file year is.
out = run([
    record(OLD_FILE, [(3000, "2025-12-31", "K", "2025"), (3000, "2026-01-02", "K", "2026")]),
])
check(len(out) == 2, "same file, same cargo number, booking years 2025 and 2026: both stay")

# 5. Several cargo numbers across years keep exactly one record per (year, cargo).
out = run([
    record(OLD_FILE, [(1, "2025-02-01", "a", "o1"), (2, "2025-02-01", "a", "o2"), (3, "2026-02-01", "a", "o3")]),
    record(NEW_FILE, [(1, "2026-02-01", "b", "n1"), (2, "2025-02-01", "b", "n2"), (3, "2026-02-01", "b", "n3")]),
])
check(sorted(out["NOTE"]) == ["n1", "n2", "n3", "o1"],
      "mixed years: 2025/1 stays, 2026/1 added, 2025/2 and 2026/3 take the newest version")
check(len(out) == 4, "mixed years: four shipments in total")

# 6. A row without a readable booking date is deduplicated on the cargo number alone.
out = run([
    record(OLD_FILE, [(4000, None, "K", "old version")]),
    record(NEW_FILE, [(4000, None, "K", "new version")]),
])
check(len(out) == 1 and out["NOTE"].iloc[0] == "new version", "no booking date: newest version of the cargo number wins")

# 7. The helper column does not leak into the output.
check("_booking_year" not in out.columns, "the helper column is not in the output")

# 8. A missing booking date column stops with a plain message.
broken = record(OLD_FILE, [(1, "2026-01-01", "K", "x")])
broken["InvokeValue"] = broken["InvokeValue"].drop(columns=["ACILIS_TARIHI"])
try:
    run([broken])
    check(False, "missing booking date column stops the run")
except PipelineValidationError as error:
    check("booking date column" in str(error), "missing booking date column stops the run with a plain message")

print()
if failures:
    print(f"{len(failures)} check(s) FAILED")
    sys.exit(1)
print("All checks passed")
