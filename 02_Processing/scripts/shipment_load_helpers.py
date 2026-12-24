"""
File: shipment_load_helpers.py
Layer: 02_Processing / Load-step helper (Phase 2)
Responsibility: shipment_id collision-safety check, per ADR 016's
                Load-time collision detection note (added 2026-09-09),
                and the readable failure report both loaders print
                (find_data_problems, explain_failure; SHWX-00102), rows without a
                shipment_key and stored shipments with no match in the new files
                (drop_rows_without_key, find_unmatched_stored; SHWX-00105, ADR 020 section 7).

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


# ---------------------------------------------------------------------------
# Rows without a shipment_key, and stored shipments with no match in the new
# files (ADR 020, section 7; SHWX-00105)
#
# A load replaces only the shipments named in its files, so a stored shipment
# that is missing from a newer export used to stay behind unnoticed. Now:
#   1. drop_rows_without_key() leaves rows with an empty shipment_key out of the
#      load and describes them in plain words. Such a row cannot be matched.
#   2. find_unmatched_stored() compares what is stored with what is about to be
#      loaded and returns one reason per stored shipment that has no match, so
#      the load stops with all of them listed. It is READ-ONLY.
#
# Two shipments match when the booking year, the shipment_key and the cargo
# number are all equal. A shipment_id that is in the new files matches by
# itself (that is the ordinary replace of ADR 020).
# ---------------------------------------------------------------------------

YEAR_DIVISOR = 10 ** 10          # shipment_id = year * 10^10 + cargo_id * 10^5 + position_id (ADR 016)
MAX_UNMATCHED_SHOWN = 25


def _key_text(value) -> str:
    """The shipment_key of a cell as comparable text; empty or missing -> ''."""
    if value is None or (isinstance(value, float) and value != value):
        return ""
    return _as_key(value).strip()


def drop_rows_without_key(df, file_name: str):
    """
    Splits df into (rows with a shipment_key, rows without, notice).
    notice is one plain sentence, or "" when every row has a key. Never raises.
    """
    empty = df["shipment_key"].map(lambda value: _key_text(value) == "")
    kept, dropped = df[~empty], df[empty]
    if dropped.empty:
        return kept, dropped, ""
    ids = sorted({str(int(i)) for i in dropped["shipment_id"]})
    notice = (
        f"{file_name}: {len(dropped)} row(s) of {len(ids)} shipment(s) have no shipment_key and "
        f"are NOT loaded, because a shipment without a key cannot be matched to a stored one "
        f"(shipment_id: {_shown(ids)})."
    )
    return kept, dropped, notice


def find_unmatched_stored(cur, tables: list[str], frames: list, no_key_ids: set[int]):
    """
    READ-ONLY. Returns (reasons, replaced_ids).

    reasons      one plain-language line per problem; empty when every stored
                 shipment is matched. The first line states the rule and the
                 next step, then one line per unmatched stored shipment.
    replaced_ids stored shipment_ids that a new shipment replaces under a new
                 position number (same booking year, shipment_key and cargo
                 number). The caller deletes them with the rest.

    frames are the incoming rows that WILL be loaded (rows without a key already
    removed). no_key_ids are the shipment_ids of the rows that were removed, so
    the report can say why a stored shipment is not matched.
    """
    incoming = {}                                   # shipment_id -> (year, cargo, position, key)
    for df in frames:
        for sid, cargo, position, key in zip(df["shipment_id"], df["cargo_id"], df["position_id"], df["shipment_key"]):
            incoming.setdefault(int(sid), (int(sid) // YEAR_DIVISOR, int(cargo), int(position), _key_text(key)))

    by_triple = {(y, k, c): sid for sid, (y, c, _, k) in incoming.items()}
    by_year_cargo = {(y, c): sid for sid, (y, c, _, k) in incoming.items()}
    by_year_key = {(y, k): sid for sid, (y, c, _, k) in incoming.items()}
    by_cargo_key = {(c, k): sid for sid, (y, c, _, k) in incoming.items()}

    union = " UNION ALL ".join(
        f"SELECT shipment_id, cargo_id, position_id, shipment_key, source_manifest_timestamp, "
        f"'{table}' AS tbl FROM {table}" for table in tables
    )
    cur.execute(
        "SELECT shipment_id, max(cargo_id), max(position_id), max(coalesce(btrim(shipment_key), '')), "
        "max(source_manifest_timestamp), string_agg(DISTINCT tbl, ' and ' ORDER BY tbl) "
        f"FROM ({union}) s GROUP BY shipment_id ORDER BY shipment_id"
    )

    replaced_ids: list[int] = []
    details: list[str] = []
    for sid, cargo, position, key, loaded_ts, where in cur.fetchall():
        sid = int(sid)
        if sid in incoming:
            continue                                # same shipment_id: the ordinary replace
        year = sid // YEAR_DIVISOR
        if key and (year, key, int(cargo)) in by_triple:
            replaced_ids.append(sid)                # same shipment under a new position number
            continue

        who = (
            f"shipment_id {sid} (booking year {year}, cargo number {cargo}, position {position}, "
            f"shipment_key {key or 'none'}) in {where}, last loaded from the export of "
            f"{loaded_ts:%Y-%m-%d}: "
        )
        if sid in no_key_ids:
            why = "the new file has this shipment but without a shipment_key, so its rows are not loaded."
        elif (year, int(cargo)) in by_year_cargo:
            other = by_year_cargo[(year, int(cargo))]
            why = (f"the new file(s) hold shipment_id {other} with the same booking year and cargo number "
                   f"but shipment_key {incoming[other][3]}: only the shipment_key differs.")
        elif key and (year, key) in by_year_key:
            other = by_year_key[(year, key)]
            why = (f"the new file(s) hold shipment_id {other} with the same booking year and shipment_key "
                   f"but cargo number {incoming[other][1]}: only the cargo number differs.")
        elif key and (int(cargo), key) in by_cargo_key:
            other = by_cargo_key[(int(cargo), key)]
            why = (f"the new file(s) hold shipment_id {other} with the same cargo number and shipment_key "
                   f"but booking year {incoming[other][0]}: only the booking year differs.")
        elif not key:
            why = "it has no shipment_key, so it cannot be matched, and its shipment_id is not in the new file(s)."
        else:
            why = ("nothing in the new file(s) has the same booking year, shipment_key or cargo number: "
                   "the shipment left the export, or Phase 0 dropped it.")
        details.append(who + why)

    if not details:
        return [], replaced_ids

    shown = details[:MAX_UNMATCHED_SHOWN]
    if len(details) > MAX_UNMATCHED_SHOWN:
        shown.append(f"... and {len(details) - MAX_UNMATCHED_SHOWN} more stored shipment(s) without a match.")
    header = (
        f"{len(details)} stored shipment(s) have no match in the new file(s). Two shipments match when the "
        f"booking year, the shipment_key and the cargo number are all equal. Nothing was changed. "
        f"Fix the source data and run the pipeline again; there is no way to continue past this stop."
    )
    return [header] + shown, replaced_ids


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
