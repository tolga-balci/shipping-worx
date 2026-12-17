"""
Hard stop for ocean shipments that have a container count but no container
type (ADR 019). Shared by the Phase 0 and Phase 1 ocean runners, and expects
the raw Turkish column names both of them see before the output-stage rename.
"""

import pandas as pd

from config import (
    CONTAINER_20FT_COLUMN,
    CONTAINER_40FT_COLUMN,
    CONTAINER_TYPE_COLUMN,
    CONTAINER_TYPE_KNOWN_EXCEPTIONS,
)


class ContainerTypeMissingError(Exception):
    """A shipment outside the known exceptions has a count but no type."""


def enforce_container_type_present(df: pd.DataFrame) -> None:
    """Raise if any non-excepted row has a container count and no type."""
    twenty = pd.to_numeric(df[CONTAINER_20FT_COLUMN], errors="coerce").fillna(0)
    forty = pd.to_numeric(df[CONTAINER_40FT_COLUMN], errors="coerce").fillna(0)
    # Phase 0 holds an empty cell as "" in memory; Phase 1 reads it back as NaN.
    missing = df[CONTAINER_TYPE_COLUMN].fillna("").astype(str).str.strip() == ""
    affected = df[((twenty > 0) | (forty > 0)) & missing]

    offending = []
    for _, row in affected.iterrows():
        booked = pd.to_datetime(row["ACILIS_TARIHI"], errors="coerce")
        cargo = pd.to_numeric(row["YUK NO"], errors="coerce")
        position = pd.to_numeric(row["POZISYON NO"], errors="coerce")
        # An incomplete identity can never match an exception, so it stops.
        complete = not (pd.isna(booked) or pd.isna(cargo) or pd.isna(position))
        if complete and (booked.year, int(cargo), int(position)) in CONTAINER_TYPE_KNOWN_EXCEPTIONS:
            continue
        offending.append(
            f"  YUK NO {row['YUK NO']}, POZISYON NO {row['POZISYON NO']}, "
            f"booked {row['ACILIS_TARIHI']}, file {row.get('Source_Manifest_File', 'unknown')}"
        )

    if offending:
        raise ContainerTypeMissingError(
            f"{len(offending)} shipment(s) have a container count but no "
            f"{CONTAINER_TYPE_COLUMN}. Fix at the source and re-run:\n" + "\n".join(offending)
        )
