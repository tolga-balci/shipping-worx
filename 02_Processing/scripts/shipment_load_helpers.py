"""
File: shipment_load_helpers.py
Layer: 02_Processing / Load-step helper (Phase 2)
Responsibility: shipment_id collision-safety check, per ADR 016's
                Load-time collision detection note (added 2026-09-09).

Used by both loaders, run_phase02_ocean_fcl_lcl_load.py (against both
ocean tables, ADR 020) and run_phase02_air_load.py. The module works
against ANY table with shipment_id/cargo_id/position_id columns.
test_shipment_load_safety.py exercises it on a throwaway PostgreSQL
cluster, never on the real database.
"""

from enum import Enum


class LoadDecision(Enum):
    INSERT = "insert"              # no existing row -- safe to insert
    SAFE_UPDATE = "safe_update"    # existing row, same (cargo_id, position_id) -- legitimate re-load
    COLLISION = "collision"        # existing row, DIFFERENT (cargo_id, position_id) -- hard stop, do not write


def check_shipment_load_safety(
    cursor, table_name: str, shipment_id: int, cargo_id: int, position_id: int
) -> LoadDecision:
    """
    Determines whether a row is safe to insert/update, per ADR 016's
    Load-time collision detection note: an INSERT ... ON CONFLICT
    (shipment_id) DO UPDATE is NOT safe on its own, since it cannot
    distinguish a legitimate re-load of the same shipment (same
    cargo_id/position_id, something else changed) from a genuine
    collision (different cargo_id/position_id pairs computing the same
    shipment_id -- the narrow Dec 30-31 boundary risk ADR 016
    documents).

    READ-ONLY -- performs no write itself. Caller decides what to do
    with the returned LoadDecision:
      - INSERT / SAFE_UPDATE -> proceed as normal.
      - COLLISION -> halt that row's load and log full identifying
        detail (both cargo_id/position_id pairs, both source dates,
        the colliding shipment_id) -- never proceed, never
        auto-resolve. Matches ADR 016's Collision resolution mechanism:
        a human investigates and records a correction in the
        year-override conversion table, then Phase 1 is re-run. This
        function's job stops at DETECTING the collision, not resolving
        it.

    table_name is parameterized, so one helper serves every fact table.
    It is interpolated directly (not a query parameter, since
    PostgreSQL doesn't allow parameterizing identifiers) -- acceptable
    here because it is always a hardcoded, trusted constant supplied by
    this codebase, never external input.
    """
    query = f"SELECT cargo_id, position_id FROM {table_name} WHERE shipment_id = %s"
    cursor.execute(query, (shipment_id,))
    existing = cursor.fetchone()

    if existing is None:
        return LoadDecision.INSERT

    existing_cargo_id, existing_position_id = existing
    if existing_cargo_id == cargo_id and existing_position_id == position_id:
        return LoadDecision.SAFE_UPDATE

    return LoadDecision.COLLISION
