"""
File: shipment_load_helpers.py
Layer: 02_Processing / Load-step helper (Phase 2)
Responsibility: shipment_id collision-safety check, per ADR 016's
                Load-time collision detection note (added 2026-09-09),
                and the readable failure report both loaders print
                (find_data_problems, explain_failure; SHWX-00102).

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


# ---------------------------------------------------------------------------
# Readable failure reports (SHWX-00102)
#
# A failed load must tell the operator WHY in plain words, not show a Python
# traceback. Two parts:
#   1. find_data_problems() looks for the two most common data-level causes
#      BEFORE any write -- a value with no row in the table a foreign key
#      points to, and an empty cell in a NOT NULL column -- and reports ALL
#      of them at once. The database alone would stop at the first one.
#   2. explain_failure() turns whatever exception ended the run into a list of
#      reasons, one line each, for the console and for metadata.etl_runs.notes.
# ---------------------------------------------------------------------------

MAX_VALUES_SHOWN = 10


class LoadRefused(RuntimeError):
    """The load stopped for reasons that can be named. `reasons` holds one line per reason."""

    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def _as_key(value) -> str:
    """Text form of a cell for comparison in SQL: 9407.0 -> '9407'."""
    if hasattr(value, "item"):          # numpy scalar -> python scalar
        value = value.item()
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def _shown(values: list[str]) -> str:
    head = ", ".join(values[:MAX_VALUES_SHOWN])
    extra = len(values) - MAX_VALUES_SHOWN
    return head + (f" ... and {extra} more" if extra > 0 else "")


def find_data_problems(cursor, table_name: str, df, columns: list[str]) -> list[str]:
    """
    READ-ONLY. Returns one sentence per problem found in df for table_name,
    or an empty list. Looks at:
      - single-column foreign keys: values with no row in the referenced table
      - NOT NULL columns: rows with an empty cell
    Composite foreign keys are left to the database's own error, which
    explain_failure() still translates.
    """
    problems: list[str] = []

    cursor.execute(
        """
        SELECT a.attname, rn.nspname || '.' || rc.relname, ra.attname
          FROM pg_constraint c
          JOIN pg_attribute a  ON a.attrelid = c.conrelid  AND a.attnum  = c.conkey[1]
          JOIN pg_class rc     ON rc.oid = c.confrelid
          JOIN pg_namespace rn ON rn.oid = rc.relnamespace
          JOIN pg_attribute ra ON ra.attrelid = c.confrelid AND ra.attnum = c.confkey[1]
         WHERE c.contype = 'f' AND c.conrelid = %s::regclass AND array_length(c.conkey, 1) = 1
         ORDER BY a.attname
        """,
        (table_name,),
    )
    for column, ref_table, ref_column in cursor.fetchall():
        if column not in columns or column not in df.columns:
            continue
        keys = df[column].dropna().map(_as_key)
        distinct = sorted(set(keys))
        if not distinct:
            continue
        cursor.execute(
            f"SELECT v FROM unnest(%s::text[]) AS v "
            f"WHERE NOT EXISTS (SELECT 1 FROM {ref_table} r WHERE r.{ref_column}::text = v)",
            (distinct,),
        )
        missing = sorted(row[0] for row in cursor.fetchall())
        if missing:
            rows = int(keys.isin(missing).sum())
            problems.append(
                f"{table_name}.{column}: {rows} row(s) use {len(missing)} value(s) that do not "
                f"exist in {ref_table}.{ref_column}: {_shown(missing)}. Either the file is older "
                f"than a change to that reference data (re-run Phase 1 and the split), or the "
                f"value is missing from the reference table."
            )

    cursor.execute(
        "SELECT attname FROM pg_attribute WHERE attrelid = %s::regclass "
        "AND attnotnull AND attnum > 0 AND NOT attisdropped ORDER BY attnum",
        (table_name,),
    )
    for (column,) in cursor.fetchall():
        if column not in columns or column not in df.columns:
            continue
        empty = df[column].isna()
        if empty.any():
            ids = sorted(set(df.loc[empty, "shipment_id"].map(_as_key))) if "shipment_id" in df.columns else []
            problems.append(
                f"{table_name}.{column}: {int(empty.sum())} row(s) are empty but the column "
                f"does not allow empty values"
                + (f" (shipment_id: {_shown(ids)})" if ids else "")
                + ". Fix the source data or the conversion table and re-run Phase 1."
            )

    return problems


def explain_failure(exc: BaseException) -> list[str]:
    """One plain-language line per reason a load stopped. Never raises."""
    if isinstance(exc, LoadRefused):
        return list(exc.reasons)

    # Our own named stops (stale file, collision) already carry a full sentence.
    if type(exc).__name__ in ("StaleLoadError", "CollisionError"):
        return [str(exc)]

    if isinstance(exc, FileNotFoundError):
        return [f"Input file not found: {exc.filename or exc}"]

    try:
        import psycopg2
        if isinstance(exc, psycopg2.Error):
            diag = getattr(exc, "diag", None)
            message = (getattr(diag, "message_primary", None) or str(exc)).strip()
            detail = (getattr(diag, "message_detail", None) or "").strip()
            code = exc.pgcode or "no code"
            hints = {
                "23503": "A value points to a row that does not exist in the referenced table.",
                "23502": "A column that does not allow empty values received an empty cell.",
                "23505": "A row with the same unique key is already stored.",
                "42501": "The database role has no permission for this action (grants are applied by hand).",
                "42P01": "A table the loader needs does not exist in this database.",
            }
            line = f"Database refused the write ({code}): {message}"
            if detail:
                line += f" {detail}"
            if exc.pgcode in hints:
                line += f" -- {hints[exc.pgcode]}"
            return [line]
    except ImportError:
        pass

    if isinstance(exc, (ValueError, RuntimeError)):
        return [str(exc)]

    return [f"Unexpected {type(exc).__name__}: {exc}. Run again with --debug for the traceback."]
