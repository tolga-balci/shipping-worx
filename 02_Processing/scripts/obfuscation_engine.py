"""
File: obfuscation_engine.py  (lives in 02_Processing/scripts/)
Layer: 02_Processing / Engine
Responsibility: Field-by-field obfuscation logic for Phase 1. Each
                obfuscation target gets its own apply_*_obfuscation()
                function operating on a pandas DataFrame.

DESIGN
------
Mirrors transform_engine.py / data_aggregator.py's split: this module owns
ZERO I/O and ZERO CLI concerns, WITH ONE DELIBERATE EXCEPTION (see below).
run_phase1_obfuscation.py (the runner) decides which file to read, which
steps to run, and where to write the result. This module only knows how
to turn source values into anonymised IDs, one field-group at a time,
given a DataFrame and the obfuscation conversion-table directory
(config.OBFUSCATION_DIR).

THE ONE EXCEPTION: apply_karsi_pozisyon_obfuscation(), apply_mbl_obfuscation()
(both added 2026-07-30), and apply_sefer_no_obfuscation() (added
2026-08-10) all read AND WRITE a persistent assignment file via
load_assignment_table()/save_assignment_table(). Unlike every other
step's static, hand-curated conversion table, these three need the
SAME real value to always produce the SAME obfuscated replacement
across EVERY run, not just within one -- new real values appear with
essentially every shipment, so the usual hard-fail-and-wait-for-a-
manual-update policy would break the pipeline on nearly every run. See
those three functions' docstrings for the full rationale.

Every apply_*_obfuscation() function:
  1. Loads its own conversion table via load_conversion_table().
  2. Mutates df's columns in place — only the columns it owns (see
     config.py's VENDOR_OBFUSCATION_COLUMNS / CUSTOMER_OBFUSCATION_COLUMNS
     for which columns belong to which step). For SAME-COLUMN steps
     (vendor, customer) these column sets never overlap, so their order
     never matters. apply_load_port_obfuscation() is the one EXCEPTION:
     it is a CROSS-column step — it reads the already-obfuscated
     vendor_id out of GONDERICI and writes into YUKLEME LIMANI, so it can
     only run after the vendor step. OBFUSCATION_STEPS below is ordered
     to enforce this; see LOAD_PORT_* in config.py for the full rationale.
  3. HARD-FAILS on any unmapped value (2026-07-20 -- changed from an
     earlier non-fatal "log and continue" design). If a value in a target
     column has no entry in that step's conversion table, the function
     raises ObfuscationValidationError immediately, naming the exact
     column(s) and value(s) that weren't found. This mirrors
     transform_engine.PipelineValidationError's role in Phase 0: a
     data-quality gap must stop the run, not produce a partially
     obfuscated file that looks complete.

     Rationale: obfuscation exists to guarantee no real company name
     reaches downstream/exported data. A silently-skipped name is not a
     minor gap -- it's exactly the failure mode obfuscation is meant to
     prevent. Better to stop the pipeline and force a conversion-table
     update than to ship a row with a real name still in it.

ADDING A NEW FIELD
-------------------
  1. Add the column name(s) + conversion table filename/key-column/
     value-column to config.py's OBFUSCATION section.
  2. Write apply_<target>_obfuscation(df, conv_dir) -> replaced_counts
     here, following apply_vendor_obfuscation() below as a template.
  3. Register it in OBFUSCATION_STEPS at the bottom of this file.
     run_phase1_obfuscation.py iterates that list — it does not need to
     change when a new step is added.
"""

from __future__ import annotations

import random
from pathlib import Path

import numpy as np
import pandas as pd

from config import (
    VENDOR_CONVERSION_FILE,
    VENDOR_KEY_COL,
    VENDOR_VAL_COL,
    VENDOR_OBFUSCATION_COLUMNS,
    CUSTOMER_CONVERSION_FILE,
    CUSTOMER_KEY_COL,
    CUSTOMER_VAL_COL,
    CUSTOMER_OBFUSCATION_COLUMNS,
    VESSEL_CONVERSION_FILE,
    VESSEL_KEY_COL,
    VESSEL_VAL_COL,
    VESSEL_OBFUSCATION_COLUMNS,
    LOAD_PORT_CONVERSION_FILE,
    LOAD_PORT_KEY_COL,
    LOAD_PORT_VAL_COL,
    LOAD_PORT_KEY_COLUMN,
    LOAD_PORT_TARGET_COLUMN,
    DISCHARGE_PORT_CONVERSION_FILE,
    DISCHARGE_PORT_KEY_COL,
    DISCHARGE_PORT_VAL_COL,
    DISCHARGE_PORT_KEY_COLUMN,
    DISCHARGE_PORT_TARGET_COLUMN,
    FINAL_DESTINATION_CONVERSION_FILE,
    FINAL_DESTINATION_KEY_COL,
    FINAL_DESTINATION_VAL_COL,
    FINAL_DESTINATION_KEY_COLUMN,
    FINAL_DESTINATION_TARGET_COLUMN,
    TRANSSHIPMENT_CONVERSION_FILE,
    TRANSSHIPMENT_KEY_COL,
    TRANSSHIPMENT_VAL_COL,
    TRANSSHIPMENT_LOAD_PORT_COLUMN,
    TRANSSHIPMENT_DISCHARGE_PORT_COLUMN,
    TRANSSHIPMENT_TARGET_COLUMN,
    KARSI_POZISYON_COLUMN,
    KARSI_EXPECTED_LENGTH,
    KARSI_CUSTOMER_SOURCE_COLUMN,
    KARSI_DISCHARGE_SOURCE_COLUMN,
    KARSI_DIRECTION_CHOICES,
    KARSI_REGION_CONVERSION_FILE,
    KARSI_REGION_KEY_COL,
    KARSI_REGION_VAL_COL,
    KARSI_ASSIGNMENT_FILE,
    CARRIER_CONVERSION_FILE,
    CARRIER_KEY_COL,
    CARRIER_VAL_COL,
    MBL_CARRIER_SOURCE_COLUMN,
    MBL_TARGET_COLUMN,
    MBL_RANDOM_DIGIT_COUNT,
    MBL_ASSIGNMENT_FILE,
    SEFER_NO_COLUMN,
    SEFER_NO_ASSIGNMENT_FILE,
    STATUS_CONVERSION_FILE,
    STATUS_KEY_COL,
    STATUS_VAL_COL,
    STATUS_OBFUSCATION_COLUMNS,
    STAFF_CONVERSION_FILE,
    STAFF_KEY_COL,
    STAFF_VAL_COL,
    STAFF_OBFUSCATION_COLUMNS,
    LOAD_PORT_AGENT_CONVERSION_FILE,
    LOAD_PORT_AGENT_KEY_COL,
    LOAD_PORT_AGENT_VAL_COL,
    LOAD_PORT_AGENT_OBFUSCATION_COLUMNS,
    DISCHARGE_PORT_AGENT_SOURCE_COLUMN,
    DISCHARGE_PORT_AGENT_TARGET_COLUMN,
    OPERATIONS_BRANCH_CONVERSION_FILE,
    OPERATIONS_BRANCH_KEY_COL,
    OPERATIONS_BRANCH_VAL_COL,
    OPERATIONS_BRANCH_OBFUSCATION_COLUMNS,
    JOB_TYPE_CONVERSION_FILE,
    JOB_TYPE_KEY_COL,
    JOB_TYPE_VAL_COL,
    JOB_TYPE_OBFUSCATION_COLUMNS,
    MOTHER_CARRIER_CONVERSION_FILE,
    MOTHER_CARRIER_KEY_COL,
    MOTHER_CARRIER_VAL_COL,
    MOTHER_CARRIER_OBFUSCATION_COLUMNS,
    COLUMN_RENAME_FILE,
    COLUMN_RENAME_KEY_COL,
    COLUMN_RENAME_VAL_COL,
    COLUMN_RENAME_DROP_MARKER,
    AIR_MAWB_COLUMN,
    AIR_MAWB_ASSIGNMENT_FILE,
    AIR_CARRIER_OBFUSCATION_COLUMNS,
    AIR_LOAD_PORT_CONVERSION_FILE,
    AIR_LOAD_PORT_KEY_COL,
    AIR_LOAD_PORT_VAL_COL,
    AIR_LOAD_PORT_KEY_COLUMN,
    AIR_LOAD_PORT_TARGET_COLUMN,
    AIR_DISCHARGE_PORT_CONVERSION_FILE,
    AIR_DISCHARGE_PORT_KEY_COL,
    AIR_DISCHARGE_PORT_VAL_COL,
    AIR_DISCHARGE_PORT_KEY_COLUMN,
    AIR_DISCHARGE_PORT_TARGET_COLUMN,
    AIR_KARSI_POZISYON_COLUMN,
    AIR_KARSI_ASSIGNMENT_FILE,
    AIR_COLUMN_RENAME_FILE,
    SHIPMENT_ID_COLUMN,
    SHIPMENT_ID_CARGO_ID_COLUMN,
    SHIPMENT_ID_POSITION_ID_COLUMN,
    SHIPMENT_ID_YEAR_SOURCE_COLUMN,
    SHIPMENT_ID_ID_CEILING,
    SHIPMENT_ID_YEAR_OVERRIDE_FILE,
    SHIPMENT_ID_YEAR_OVERRIDE_KEY_COL,
    SHIPMENT_ID_YEAR_OVERRIDE_VAL_COL,
    CONTAINER_TYPE_CONVERSION_FILE,
    CONTAINER_TYPE_KEY_COL,
    CONTAINER_TYPE_VAL_COL,
    CONTAINER_20FT_COLUMN,
    CONTAINER_40FT_COLUMN,
    CONTAINER_TYPE_COLUMN,
    CONTAINER_TEU_COLUMN,
    DEBUG_ROW_ID_COLUMN,
)


class ObfuscationValidationError(Exception):
    """
    Raised when one or more values in an obfuscation target column have
    no entry in that step's conversion table. Mirrors
    transform_engine.PipelineValidationError's role in Phase 0 -- a
    data-quality gap that stops the run, not something to log and
    continue past.

    Carries structured detail (unmapped_by_column) so the runner can
    write one record_error() row per affected column, same pattern
    run_phase0_ocean_consolidation.py uses for schema validation
    failures (one row per issue type, not one flattened blob).
    """

    def __init__(self, step: str, unmapped_by_column: dict[str, set]):
        self.step = step
        # Keep only columns that actually had a gap -- callers should not
        # have to filter empty sets back out.
        self.unmapped_by_column = {col: vals for col, vals in unmapped_by_column.items() if vals}

        lines = [f"[{step}] Unmapped value(s) -- obfuscation cannot proceed:"]
        for col, values in self.unmapped_by_column.items():
            lines.append(f"  {col}: {sorted(values)}")
        super().__init__("\n".join(lines))


def load_conversion_table(conv_dir: Path, filename: str, key_col: str, val_col: str) -> dict:
    """
    Load a two-column ';'-delimited, UTF-8-BOM CSV conversion table into a
    {key: value} dict. This is the encoding/delimiter every conversion
    table in 02_Processing/obfuscation/ uses today (Excel's default CSV
    export on Turkish-locale Windows) — override at the call site if a
    future table differs.

    Raises ValueError on duplicate keys rather than silently resolving
    them via dict-construction order (last one wins): a duplicate key
    mapping to two different IDs is a data-quality defect in the
    conversion table itself and must be fixed at the source, not masked
    here.
    """
    path = conv_dir / filename
    df = pd.read_csv(path, sep=";", encoding="utf-8-sig")

    dupes = df[df.duplicated(key_col, keep=False)]
    if not dupes.empty:
        raise ValueError(
            f"Duplicate keys in {filename} under '{key_col}':\n{dupes.to_string(index=False)}"
        )

    return dict(zip(df[key_col], df[val_col]))


def load_assignment_table(conv_dir: Path, filename: str) -> dict:
    """
    Load a persistent real_value -> assigned_value assignment table --
    the growing, self-populating counterpart to load_conversion_table().
    Used by apply_karsi_pozisyon_obfuscation() and apply_mbl_obfuscation(),
    the two steps that need the SAME real value to always produce the
    SAME obfuscated replacement, across every run, not just within one.

    Unlike every static conversion table in this module, a MISSING file
    is NOT an error here: on the very first run, neither assignment file
    exists yet, and an empty dict is the correct, expected starting
    point -- new real values get assigned and persisted as they're seen,
    not hard-failed on.
    """
    path = conv_dir / filename
    if not path.exists():
        return {}
    df = pd.read_csv(path, sep=";", encoding="utf-8-sig")
    return dict(zip(df["real_value"], df["assigned_value"]))


def save_assignment_table(conv_dir: Path, filename: str, mapping: dict) -> None:
    """
    Persist a real_value -> assigned_value assignment table in full,
    sorted by key for stable, readable diffs across runs.

    THE ONE PLACE THIS MODULE WRITES A FILE -- an explicit, deliberate
    exception to the zero-I/O design described at the top of this file.
    Every other conversion table here is static and hand-curated: you
    maintain it, this module only ever reads it, and an unmapped value
    hard-fails so you can add it deliberately. KARSI POZISYON NO and
    MB/L NO can't work that way -- new real values appear with
    essentially every shipment, so a hard-fail-and-wait-for-a-manual-
    update policy would break the pipeline on nearly every run. Instead,
    the first time a real value is seen, this module assigns it and
    writes it back immediately, so every future run (today or months
    from now) finds it already there and reuses it verbatim.
    """
    path = conv_dir / filename
    rows = sorted(mapping.items())
    out = pd.DataFrame(rows, columns=["real_value", "assigned_value"])
    out.to_csv(path, sep=";", encoding="utf-8-sig", index=False)


def _enrich_unmapped_with_row_id(unmatched: pd.Series, df: pd.DataFrame, row_id_column: str = DEBUG_ROW_ID_COLUMN) -> set:
    """
    Builds a human-readable set of unmapped-value descriptions, each
    naming the value ITSELF plus the raw row_id_column value(s) (YUK NO
    by default) of every row where it occurred -- added 2026-09-23, see
    config.py's DEBUG ROW ID section for the full rationale.

    WHY THIS EXISTS: for the cross-column, order-dependent steps
    (load_port, discharge_port, final_destination, transshipment, and
    their Air equivalents), the value reported as "unmapped" is often
    already an EARLIER step's resolved output (e.g. a customer_id
    apply_customer_obfuscation() produced from ALICI's real text) rather
    than anything that ever appeared as-is in the raw source file. A
    bare unmapped value like "125" is therefore not something a human
    can search for -- confirmed a real, live case of this 2026-09-23.
    Pairing it with YUK NO (never touched by any obfuscation step,
    always genuinely present and searchable) makes every hard-fail from
    these steps traceable back to an actual row, regardless of which
    column's value is unmapped.

    unmatched: a Series of the raw (pre-lookup) key values for rows that
    failed to map, INDEXED THE SAME as df (a slice of one of df's own
    columns, not a freestanding Series) -- every caller in this module
    already has exactly this shape available at the point it would call
    this helper.

    Falls back to the bare, unenriched value (via str()) if
    row_id_column is not present in df -- defensive; should not happen
    in practice, since every step this is used by runs long before the
    output-stage rename that could remove or rename it.
    """
    if row_id_column not in df.columns:
        return set(str(v) for v in unmatched.unique())

    enriched = set()
    for val in unmatched.unique():
        matching_index = unmatched[unmatched == val].index
        row_ids = sorted(df.loc[matching_index, row_id_column].dropna().unique().tolist())
        # .item() unwraps a numpy scalar (int64/float64) to a plain
        # Python type for a clean display value -- e.g. "125" instead
        # of numpy's own "np.int64(125)" repr. Plain Python values
        # (already-obfuscated strings, etc.) don't have .item() and
        # fall through to str() as-is via the try/except.
        try:
            display_val = val.item()
        except AttributeError:
            display_val = val
        enriched.add(f"{display_val} ({row_id_column}: {row_ids})")
    return enriched


def _apply_mapping_to_columns(
    df: pd.DataFrame,
    columns: list[str],
    mapping: dict,
    step: str,
) -> dict[str, int]:
    """
    Shared replace logic used by every apply_*_obfuscation() function.
    For each column: replace values found in `mapping`. Raises
    ObfuscationValidationError, naming every column and value that had
    no entry in `mapping`, if any gap exists -- see this module's
    docstring for why this is a hard fail rather than a logged warning.

    Uses .map() + a matched-mask assignment rather than a blind
    .map().fillna(original) so cells that DON'T match keep their exact
    original value, instead of round-tripping through a Series that could
    silently upcast (e.g. an all-int column touched by a single unmatched
    NaN becoming float64).

    Columns are cast to 'object' dtype before assignment. pandas >= 3.0
    reads text columns into its new StringDtype by default, which raises
    TypeError on assigning a non-string (our vendor_id/customer_id ints)
    into any cell -- even via .loc with a boolean mask. 'object' is the
    only dtype that can hold this column's actual post-obfuscation
    content: matched cells become int IDs; unmatched cells would stay
    text, but by the time this function returns there are none left --
    any unmatched, non-null cell has already triggered the hard fail
    above.
    """
    missing_cols = [c for c in columns if c not in df.columns]
    if missing_cols:
        raise KeyError(f"Expected column(s) not found in DataFrame: {missing_cols}")

    replaced_counts: dict[str, int] = {}
    unmapped_by_column: dict[str, set] = {}

    for col in columns:
        df[col] = df[col].astype(object)
        original = df[col]
        mapped = original.map(mapping)
        matched_mask = mapped.notna()

        replaced_counts[col] = int(matched_mask.sum())

        unmatched_nonnull = original[(~matched_mask) & original.notna()]
        if not unmatched_nonnull.empty:
            unmapped_by_column[col] = set(unmatched_nonnull.unique())

        df.loc[matched_mask, col] = mapped[matched_mask]

    if unmapped_by_column:
        raise ObfuscationValidationError(step, unmapped_by_column)

    return replaced_counts


def _apply_partial_mapping_to_columns(
    df: pd.DataFrame,
    columns: list[str],
    mapping: dict,
    step: str,
) -> dict[str, int]:
    """
    PARTIAL-substitution variant of _apply_mapping_to_columns() -- NEVER
    raises ObfuscationValidationError, and does NOT require every real
    value to have an entry in `mapping`. Only values that ARE present in
    `mapping` get replaced; every other value -- unmapped, or simply not
    intended to change -- is left completely untouched.

    Built specifically for WORK_TYPE_CONVERSION_FILE (2026-08-17):
    confirmed explicitly that this table is a deliberate partial
    substitution (currently just two deprecated codes, 570/575,
    consolidated into 530), not an exhaustive lookup -- treating it with
    the hard-fail policy every other conversion-table step uses would
    stop the pipeline on nearly every row, since the vast majority of
    real IS TIPI values are correctly not in this table at all.

    Do not reach for this helper by default -- _apply_mapping_to_columns()
    with its hard-fail is deliberately the standard for this pipeline
    (see this module's docstring); only use this variant when a table's
    own design is confirmed to be partial, not just incomplete.
    """
    missing_cols = [c for c in columns if c not in df.columns]
    if missing_cols:
        raise KeyError(f"Expected column(s) not found in DataFrame: {missing_cols}")

    replaced_counts: dict[str, int] = {}

    for col in columns:
        df[col] = df[col].astype(object)
        original = df[col]

        # Filter to matched keys FIRST, then .map() only that subset --
        # NOT original.map(mapping) followed by a matched_mask slice.
        # .map() over the WHOLE column forces every unmatched value to
        # NaN in the intermediate Series, which upcasts the ENTIRE
        # Series (including the matched values) to float64 before the
        # slice even happens -- confirmed 2026-08-17: a clean int
        # conversion-table value (530) was coming out the other end as
        # 530.0 (Python float), while every untouched value in the same
        # column stayed a genuine int, silently producing a mixed-type
        # column. Filtering first avoids ever constructing that
        # NaN-containing intermediate.
        matched_mask = original.isin(mapping.keys())
        replaced_counts[col] = int(matched_mask.sum())

        df.loc[matched_mask, col] = original[matched_mask].map(mapping)
        # Everything else -- unmapped values, nulls -- is left exactly
        # as it was. No ObfuscationValidationError is ever raised here.

    return replaced_counts


def _apply_mapping_key_to_target(
    df: pd.DataFrame,
    key_column: str,
    target_column: str,
    mapping: dict,
    step: str,
) -> dict[str, int]:
    """
    Cross-column variant of _apply_mapping_to_columns(). Looks values up
    in `key_column` and writes the mapped result into `target_column` --
    a DIFFERENT column, not key_column itself. Used by
    apply_load_port_obfuscation(): key_column=GONDERICI (already holding
    vendor_id, not a name), target_column=YUKLEME LIMANI.

    Unlike _apply_mapping_to_columns(), target_column's ORIGINAL content
    is irrelevant to matching -- every row where key_column has a mapped
    value gets target_column overwritten, regardless of what was there
    before. A blank/missing YUKLEME LIMANI is not a reason to skip a row;
    the vendor's port_id is what belongs there.

    Null handling: a null key_column value is skipped (nothing to look
    up -- not an error). A NON-null key_column value with no entry in
    `mapping` hard-fails via ObfuscationValidationError, naming
    key_column and every unmapped value found in it -- same policy as
    _apply_mapping_to_columns().
    """
    if key_column not in df.columns:
        raise KeyError(f"Key column not found in DataFrame: {key_column}")
    if target_column not in df.columns:
        raise KeyError(f"Target column not found in DataFrame: {target_column}")

    df[target_column] = df[target_column].astype(object)

    keys = df[key_column]
    mapped = keys.map(mapping)
    matched_mask = mapped.notna()

    unmatched_nonnull = keys[(~matched_mask) & keys.notna()]
    if not unmatched_nonnull.empty:
        raise ObfuscationValidationError(
            step, {key_column: _enrich_unmapped_with_row_id(unmatched_nonnull, df)}
        )

    df.loc[matched_mask, target_column] = mapped[matched_mask]

    return {target_column: int(matched_mask.sum())}


def _apply_pair_mapping_to_new_column(
    df: pd.DataFrame,
    key_column_a: str,
    key_column_b: str,
    mapping: dict,
    target_column: str,
    step: str,
) -> dict[str, int]:
    """
    Composite-key variant of _apply_mapping_key_to_target(). Combines TWO
    key columns -- key_column_a and key_column_b -- into a single string
    key "{key_column_a_value}_{key_column_b_value}", looks that up in
    `mapping`, and writes the result into target_column. Used by
    apply_transshipment_obfuscation(): key_column_a=YUKLEME LIMANI
    (load_port_id), key_column_b=VARIS LIMANI (discharge_port_id).

    Unlike _apply_mapping_key_to_target(), target_column does not exist
    yet on entry -- this function creates it. This is the one step in the
    pipeline that changes the DataFrame's shape rather than just its
    values; see config.py's TRANSSHIPMENT section for why that was chosen
    over renaming an existing column.

    Null handling: a row where EITHER key column is null has nothing to
    look up and is skipped (not an error) -- both sides of the pair must
    be present to attempt a match. A row where both are present but the
    resulting pair key has no entry in `mapping` hard-fails via
    ObfuscationValidationError, naming the unmapped pair key(s) found.

    A row where GONDERICI or ALICI was null earlier in the pipeline would
    have left YUKLEME LIMANI/VARIS LIMANI as un-obfuscated text rather
    than an int, since a null key column is skipped -- not an error --
    by every step upstream. That text still reads as "present" (non-null)
    here, so it is explicitly checked for and hard-fails cleanly via
    ObfuscationValidationError, naming the exact non-numeric value(s),
    rather than crashing on a raw astype(int) call. Confirmed hit in
    practice 2026-07-30 (a row with null ALICI left VARIS LIMANI as the
    literal text "COLUMBUS").
    """
    if key_column_a not in df.columns:
        raise KeyError(f"Key column not found in DataFrame: {key_column_a}")
    if key_column_b not in df.columns:
        raise KeyError(f"Key column not found in DataFrame: {key_column_b}")

    col_a = df[key_column_a]
    col_b = df[key_column_b]
    both_present = col_a.notna() & col_b.notna()

    # Coerce to numeric rather than a raw astype(int), which throws an
    # unstructured ValueError on the first non-numeric cell it meets --
    # exactly what happened when a row's ALICI was null: the customer
    # step correctly (and silently) left that row's VARIS LIMANI as
    # un-obfuscated text, since a null key column is skipped, not an
    # error, in every other step. That text then reaches here looking
    # "present" (non-null) but is not actually a port_id. Detect it and
    # hard-fail cleanly via ObfuscationValidationError, naming the exact
    # non-numeric value(s), instead of letting pandas raise a raw
    # ValueError with no pipeline context.
    numeric_a = pd.to_numeric(col_a[both_present], errors="coerce")
    numeric_b = pd.to_numeric(col_b[both_present], errors="coerce")

    non_numeric_a = col_a[both_present][numeric_a.isna()]
    non_numeric_b = col_b[both_present][numeric_b.isna()]
    if not non_numeric_a.empty or not non_numeric_b.empty:
        unmapped_by_column: dict[str, set] = {}
        if not non_numeric_a.empty:
            unmapped_by_column[key_column_a] = set(non_numeric_a.unique())
        if not non_numeric_b.empty:
            unmapped_by_column[key_column_b] = set(non_numeric_b.unique())
        raise ObfuscationValidationError(step, unmapped_by_column)

    pair_keys = pd.Series(pd.NA, index=df.index, dtype=object)
    pair_keys.loc[both_present] = (
        numeric_a.astype(int).astype(str)
        + "_"
        + numeric_b.astype(int).astype(str)
    )

    mapped = pair_keys.map(mapping)
    matched_mask = mapped.notna()

    unmatched_nonnull = pair_keys[(~matched_mask) & pair_keys.notna()]
    if not unmatched_nonnull.empty:
        raise ObfuscationValidationError(
            step,
            {f"{key_column_a} + {key_column_b}": _enrich_unmapped_with_row_id(unmatched_nonnull, df)},
        )

    df[target_column] = pd.Series(pd.NA, index=df.index, dtype=object)
    df.loc[matched_mask, target_column] = mapped[matched_mask]

    return {target_column: int(matched_mask.sum())}


# --------------------------------------------------------------------------- #
# Step: Vendor fields -> core.vendors
#
# Columns: FATURA KESILEN FIRMA ADI, GONDERICI, MUSTERI ADI
# Table:   config.VENDOR_CONVERSION_FILE (erp_vendor_name -> vendor_id)
# --------------------------------------------------------------------------- #

def apply_vendor_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace vendor-name values in VENDOR_OBFUSCATION_COLUMNS with their
    core.vendors vendor_id, per config.VENDOR_CONVERSION_FILE.

    Raises ObfuscationValidationError if any value in these columns has
    no entry in the conversion table.
    """
    mapping = load_conversion_table(
        conv_dir, VENDOR_CONVERSION_FILE, VENDOR_KEY_COL, VENDOR_VAL_COL
    )
    return _apply_mapping_to_columns(df, VENDOR_OBFUSCATION_COLUMNS, mapping, step="vendor")


# --------------------------------------------------------------------------- #
# Step: Customer field -> core.customers
#
# Column: ALICI
# Table:  config.CUSTOMER_CONVERSION_FILE (Customer Name -> Customer ID)
#
# NOTE: config.ALICI_RENAMES (a Phase 0 business filter -- see config.py's
# BUSINESS FILTERS section) already normalizes at least one known ALICI
# variant ("[customer] JOE" -> "[customer]") before this file ever
# reaches Phase 1. That normalization must keep matching whatever spelling
# CUSTOMER_CONVERSION_FILE's Customer Name column uses for that row, or
# this step will hard-fail on it. If Phase 0's rename target and this
# table's key ever drift apart, fix them together.
# --------------------------------------------------------------------------- #

def apply_customer_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace customer-name values in CUSTOMER_OBFUSCATION_COLUMNS (ALICI)
    with their core.customers Customer ID, per
    config.CUSTOMER_CONVERSION_FILE.

    Raises ObfuscationValidationError if any value in these columns has
    no entry in the conversion table.
    """
    mapping = load_conversion_table(
        conv_dir, CUSTOMER_CONVERSION_FILE, CUSTOMER_KEY_COL, CUSTOMER_VAL_COL
    )
    return _apply_mapping_to_columns(df, CUSTOMER_OBFUSCATION_COLUMNS, mapping, step="customer")


# --------------------------------------------------------------------------- #
# Step: Vessel name (YUKLEME GEMISI) -> decoy vessel name
#
# Column: YUKLEME GEMISI
# Table:  config.VESSEL_CONVERSION_FILE (erp_vessel_name -> decoy_vessel_name)
#
# Same shape as apply_vendor_obfuscation()/apply_customer_obfuscation()
# above -- a static, hand-curated conversion table, hard-fail on any
# unmapped value -- NOT the persisted-assignment pattern used by
# KARSI POZISYON NO/MB-L NO/SEFER NO. See config.py's YUKLEME GEMISI
# section for why: vessels are a bounded, slowly-changing entity set,
# much closer in kind to vendors/customers than to a per-shipment
# transactional identifier.
# --------------------------------------------------------------------------- #

def apply_vessel_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace vessel-name values in VESSEL_OBFUSCATION_COLUMNS (YUKLEME
    GEMISI) with their decoy vessel name, per config.VESSEL_CONVERSION_FILE.

    Raises ObfuscationValidationError if any value in this column has no
    entry in the conversion table.
    """
    mapping = load_conversion_table(
        conv_dir, VESSEL_CONVERSION_FILE, VESSEL_KEY_COL, VESSEL_VAL_COL
    )
    return _apply_mapping_to_columns(df, VESSEL_OBFUSCATION_COLUMNS, mapping, step="vessel")


# --------------------------------------------------------------------------- #
# Step: Staff (PAZARLAMA TEMSILCISI ADI, MUSTERI TEMSILCISI ADI) -> core.staff
#
# Columns: PAZARLAMA TEMSILCISI ADI (account manager), MUSTERI TEMSILCISI
#          ADI (support manager)
# Table:   config.STAFF_CONVERSION_FILE (erp_staff_name -> staff_id)
#
# Same shape as apply_vendor_obfuscation() above -- multiple source
# columns sharing ONE conversion table, since the same real employee can
# legitimately appear in both roles (confirmed 2026-08-13: 8 of 15 real
# staff do). See config.py's STAFF section for the full rationale --
# this is full identity concealment, not just business-relationship
# concealment like vendor/customer/vessel.
# --------------------------------------------------------------------------- #

def apply_staff_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace employee-name values in STAFF_OBFUSCATION_COLUMNS
    (PAZARLAMA TEMSILCISI ADI, MUSTERI TEMSILCISI ADI) with their
    core.staff staff_id, per config.STAFF_CONVERSION_FILE.

    Raises ObfuscationValidationError if any value in these columns has
    no entry in the conversion table.
    """
    mapping = load_conversion_table(
        conv_dir, STAFF_CONVERSION_FILE, STAFF_KEY_COL, STAFF_VAL_COL
    )
    return _apply_mapping_to_columns(df, STAFF_OBFUSCATION_COLUMNS, mapping, step="staff")


# --------------------------------------------------------------------------- #
# Step: Load port agent (YURT ICI GEMI ACENTESI) -> core.carrier.carrier_code
#
# Column: YURT ICI GEMI ACENTESI
# Table:  config.LOAD_PORT_AGENT_CONVERSION_FILE -- the SAME conversion
#         table CARRIER_ above uses for MB/L NO (erp_carrier_name ->
#         carrier_code), now also covering YURT ICI GEMI ACENTESI's own
#         set of real agency names.
#
# NOT a decoy substitution, unlike vendor/customer/vessel/staff -- like
# CARRIER_/MB-L NO, this replaces real agency text with the REAL
# carrier_code identifying that real company. See config.py's LOAD PORT
# AGENT section for the full rationale, including why HAT ADI and YURT
# ICI GEMI ACENTESI share one conversion table despite being genuinely
# different real-world roles, and why only YURT ICI GEMI ACENTESI (not
# YURT DISI GEMI ACENTESI) is covered as of 2026-08-14.
# --------------------------------------------------------------------------- #

def apply_load_port_agent_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace agency-name values in LOAD_PORT_AGENT_OBFUSCATION_COLUMNS
    (YURT ICI GEMI ACENTESI) with their real core.carrier carrier_code,
    per config.LOAD_PORT_AGENT_CONVERSION_FILE.

    Raises ObfuscationValidationError if any value in this column has no
    entry in the conversion table.
    """
    mapping = load_conversion_table(
        conv_dir, LOAD_PORT_AGENT_CONVERSION_FILE, LOAD_PORT_AGENT_KEY_COL, LOAD_PORT_AGENT_VAL_COL
    )
    return _apply_mapping_to_columns(
        df, LOAD_PORT_AGENT_OBFUSCATION_COLUMNS, mapping, step="load_port_agent"
    )


# --------------------------------------------------------------------------- #
# Step: Discharge port agent (YURT DISI GEMI ACENTE) -> direct copy of the
# ALREADY-RESOLVED YURT ICI GEMI ACENTESI value, NOT a lookup, ORDER-
# DEPENDENT on load_port_agent
#
# Source column: YURT ICI GEMI ACENTESI (must already hold a carrier_code
#                -- see ORDER DEPENDENCY below)
# Target column: YURT DISI GEMI ACENTE (overwritten entirely, raw content
#                discarded)
#
# See config.py's DISCHARGE PORT AGENT section for the full rationale:
# this encodes a confirmed real business rule (whichever entity handles
# the load port also handles the discharge port), not an approximation
# of sparse, non-representative raw data. There is no conversion table
# and this step can never hard-fail on an unmapped value -- only on
# load_port_agent not having run yet.
#
# ORDER DEPENDENCY: this step MUST run after load_port_agent. It copies
# that step's OUTPUT, not the raw YURT ICI GEMI ACENTESI text.
# --------------------------------------------------------------------------- #

def apply_discharge_port_agent_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Copies the already-resolved YURT ICI GEMI ACENTESI value (a
    carrier_code, set by apply_load_port_agent_obfuscation()) directly
    into YURT DISI GEMI ACENTE, overwriting whatever raw text was there.

    Not a lookup: takes no conv_dir argument in spirit (accepted for a
    uniform OBFUSCATION_STEPS signature, but unused), raises no
    ObfuscationValidationError, and has no conversion table. See
    config.py's DISCHARGE PORT AGENT section for the confirmed business
    rule this encodes.

    A null YURT ICI GEMI ACENTESI produces a null YURT DISI GEMI ACENTE
    -- nulls propagate rather than leaving the original raw text in
    place.
    """
    df[DISCHARGE_PORT_AGENT_TARGET_COLUMN] = df[DISCHARGE_PORT_AGENT_SOURCE_COLUMN]
    count = int(df[DISCHARGE_PORT_AGENT_TARGET_COLUMN].notna().sum())
    return {DISCHARGE_PORT_AGENT_TARGET_COLUMN: count}


# --------------------------------------------------------------------------- #
# Step: Operations branch code (OPERASYON SUBE KODU) -> resolved branch_code
#
# Column: OPERASYON SUBE KODU
# Table:  config.OPERATIONS_BRANCH_CONVERSION_FILE (OPERASYON SUBE KODU ->
#         branch_code)
#
# Same shape as apply_load_port_agent_obfuscation() above -- a static,
# hand-curated conversion table, hard-fail on any unmapped value, NOT a
# decoy substitution. Feeds core.branch/core.operations_group
# (03_Database/Schema, built 2026-08-17). See config.py's OPERATIONS
# BRANCH CODE section for why branch_code 99 (Forwarder Network) can
# never be produced by this step alone.
# --------------------------------------------------------------------------- #

def apply_operations_branch_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace the raw code in OPERATIONS_BRANCH_OBFUSCATION_COLUMNS
    (OPERASYON SUBE KODU) with its resolved core.branch branch_code, per
    config.OPERATIONS_BRANCH_CONVERSION_FILE.

    Raises ObfuscationValidationError if any value in this column has no
    entry in the conversion table.
    """
    mapping = load_conversion_table(
        conv_dir, OPERATIONS_BRANCH_CONVERSION_FILE, OPERATIONS_BRANCH_KEY_COL, OPERATIONS_BRANCH_VAL_COL
    )
    return _apply_mapping_to_columns(
        df, OPERATIONS_BRANCH_OBFUSCATION_COLUMNS, mapping, step="operations_branch"
    )


# --------------------------------------------------------------------------- #
# Step: Job type code (IS TIPI) -> PARTIAL substitution, NEVER hard-fails
#
# Column: IS TIPI
# Table:  config.JOB_TYPE_CONVERSION_FILE
#         (erp_work_type_code_to_replace -> job_type_id)
#
# THE ONE step in this pipeline using _apply_partial_mapping_to_columns()
# instead of _apply_mapping_to_columns() -- see config.py's JOB TYPE
# CODE section and that helper's docstring for why: this table is a
# deliberate partial substitution (570/575 -> 530 as of 2026-08-17), and
# every other real IS TIPI value is correctly left untouched, not a gap
# to hard-fail on. Renamed from work_type/WORK_TYPE_* 2026-08-17 to
# match core.job_type's rename (see config.py) -- "job" is the standard
# freight-forwarding-industry term for this unit of work.
# --------------------------------------------------------------------------- #

def apply_job_type_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace IS TIPI values ONLY where they appear as a key in
    config.JOB_TYPE_CONVERSION_FILE; every other value -- the vast
    majority of real IS TIPI values -- is left completely unchanged.

    Never raises ObfuscationValidationError -- see
    _apply_partial_mapping_to_columns()'s docstring.
    """
    mapping = load_conversion_table(
        conv_dir, JOB_TYPE_CONVERSION_FILE, JOB_TYPE_KEY_COL, JOB_TYPE_VAL_COL
    )
    return _apply_partial_mapping_to_columns(
        df, JOB_TYPE_OBFUSCATION_COLUMNS, mapping, step="job_type"
    )


# --------------------------------------------------------------------------- #
# Step: Load port -> derived from vendor_id, NOT from YUKLEME LIMANI's own text
#
# Key column:    GONDERICI (must already hold vendor_id -- see ORDER
#                DEPENDENCY below)
# Target column: YUKLEME LIMANI
# Table:         config.LOAD_PORT_CONVERSION_FILE (vendor_id -> port_id)
#
# ORDER DEPENDENCY: this step MUST run after the vendor step. It reads
# GONDERICI expecting vendor_id (an obfuscated int), not the raw vendor
# name -- if the vendor step has not run yet in this pipeline invocation,
# every GONDERICI value will look unmapped against LOAD_PORT_CONVERSION_FILE
# (whose key column is vendor_id) and this step will hard-fail on the
# entire column. OBFUSCATION_STEPS below is ordered to guarantee this.
# --------------------------------------------------------------------------- #

def apply_load_port_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace YUKLEME LIMANI (loading port) with its port_id, looked up by
    the vendor_id already present in GONDERICI -- not by YUKLEME LIMANI's
    own original text. See the ORDER DEPENDENCY note above: the vendor
    step must already have run on this DataFrame.

    Raises ObfuscationValidationError if any non-null GONDERICI value
    (vendor_id) has no entry in LOAD_PORT_CONVERSION_FILE.
    """
    mapping = load_conversion_table(
        conv_dir, LOAD_PORT_CONVERSION_FILE, LOAD_PORT_KEY_COL, LOAD_PORT_VAL_COL
    )
    return _apply_mapping_key_to_target(
        df, LOAD_PORT_KEY_COLUMN, LOAD_PORT_TARGET_COLUMN, mapping, step="load_port"
    )


# --------------------------------------------------------------------------- #
# Step: Discharge port -> derived from customer_id, NOT from VARIS LIMANI's
# own text
#
# Key column:    ALICI (must already hold customer_id -- see ORDER
#                DEPENDENCY below)
# Target column: VARIS LIMANI
# Table:         config.DISCHARGE_PORT_CONVERSION_FILE (customer_id -> port_id)
#
# ORDER DEPENDENCY: this step MUST run after the customer step. It reads
# ALICI expecting customer_id (an obfuscated int), not the raw customer
# name -- if the customer step has not run yet in this pipeline invocation,
# every ALICI value will look unmapped against DISCHARGE_PORT_CONVERSION_FILE
# (whose key column is customer_id) and this step will hard-fail on the
# entire column. OBFUSCATION_STEPS below is ordered to guarantee this.
#
# Mirrors apply_load_port_obfuscation() exactly, one column swapped for its
# receiving-side equivalent: GONDERICI/YUKLEME LIMANI/vendor_id here become
# ALICI/VARIS LIMANI/customer_id.
# --------------------------------------------------------------------------- #

def apply_discharge_port_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace VARIS LIMANI (discharge port) with its port_id, looked up by
    the customer_id already present in ALICI -- not by VARIS LIMANI's own
    original text. See the ORDER DEPENDENCY note above: the customer step
    must already have run on this DataFrame.

    Raises ObfuscationValidationError if any non-null ALICI value
    (customer_id) has no entry in DISCHARGE_PORT_CONVERSION_FILE.
    """
    mapping = load_conversion_table(
        conv_dir, DISCHARGE_PORT_CONVERSION_FILE, DISCHARGE_PORT_KEY_COL, DISCHARGE_PORT_VAL_COL
    )
    return _apply_mapping_key_to_target(
        df, DISCHARGE_PORT_KEY_COLUMN, DISCHARGE_PORT_TARGET_COLUMN, mapping, step="discharge_port"
    )


# --------------------------------------------------------------------------- #
# Step: Final destination -> derived from customer_id, NOT from NIHAI VARIS
# YERI's own text
#
# Key column:    ALICI (must already hold customer_id -- see ORDER
#                DEPENDENCY below)
# Target column: NIHAI VARIS YERI
# Table:         config.FINAL_DESTINATION_CONVERSION_FILE (customer_id ->
#                location_id)
#
# ORDER DEPENDENCY: this step MUST run after the customer step, same rule as
# discharge_port. ALICI must already hold customer_id, not the raw customer
# name.
#
# Mirrors apply_discharge_port_obfuscation() exactly, one target column
# swapped: VARIS LIMANI/port_id here becomes NIHAI VARIS YERI/location_id.
# --------------------------------------------------------------------------- #

def apply_final_destination_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace NIHAI VARIS YERI (final destination) with its location_id,
    looked up by the customer_id already present in ALICI -- not by NIHAI
    VARIS YERI's own original text. See the ORDER DEPENDENCY note above:
    the customer step must already have run on this DataFrame.

    Raises ObfuscationValidationError if any non-null ALICI value
    (customer_id) has no entry in FINAL_DESTINATION_CONVERSION_FILE.
    """
    mapping = load_conversion_table(
        conv_dir, FINAL_DESTINATION_CONVERSION_FILE, FINAL_DESTINATION_KEY_COL, FINAL_DESTINATION_VAL_COL
    )
    return _apply_mapping_key_to_target(
        df, FINAL_DESTINATION_KEY_COLUMN, FINAL_DESTINATION_TARGET_COLUMN, mapping, step="final_destination"
    )


# --------------------------------------------------------------------------- #
# Step: Transshipment port -> derived from the (YUKLEME LIMANI, VARIS LIMANI)
# PAIR, written into a NEW column (TRANSSHIPMENT PORT), VARIS ULKESI left
# untouched
#
# Key columns:   YUKLEME LIMANI (load_port_id) + VARIS LIMANI
#                (discharge_port_id) -- both must already hold port_id
#                integers, see ORDER DEPENDENCY below
# Target column: TRANSSHIPMENT PORT (new -- does not exist before this step
#                runs)
# Table:         config.TRANSSHIPMENT_CONVERSION_FILE
#                ("{load_port_id}_{discharge_port_id}" -> transshipment_port_id)
#
# ORDER DEPENDENCY: this step MUST run after BOTH load_port AND
# discharge_port. It reads YUKLEME LIMANI and VARIS LIMANI expecting
# port_id integers, not the original port-name text -- if either of those
# two steps has not run yet, this step will hard-fail (or, worse, silently
# build nonsense pair keys out of raw text). OBFUSCATION_STEPS below is
# ordered to guarantee this.
#
# ROUTE-ONLY, NOT CARRIER-SPECIFIC as of 2026-07-30 -- see config.py's
# TRANSSHIPMENT section for the full rationale and the known data gap
# (5 load ports / 4 discharge ports with zero archive history will
# hard-fail here until real route data exists for them).
# --------------------------------------------------------------------------- #

def apply_transshipment_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Adds a new column, TRANSSHIPMENT PORT, populated by looking up the
    (YUKLEME LIMANI, VARIS LIMANI) pair -- both already holding port_id
    integers by this point -- against TRANSSHIPMENT_CONVERSION_FILE.
    VARIS ULKESI is left completely untouched by this step.

    Direct-service routes need no special handling: the conversion table
    already carries transshipment_port_id == discharge_port_id for those
    rows (inherited as-is from history.shipments_archive, where a direct
    route's transshipment_port column already equals its discharge_port
    column), so this step reproduces that automatically.

    See the ORDER DEPENDENCY note above: both load_port and discharge_port
    must already have run on this DataFrame.

    Raises ObfuscationValidationError if any row with both YUKLEME LIMANI
    and VARIS LIMANI present has no matching (load_port_id,
    discharge_port_id) pair in TRANSSHIPMENT_CONVERSION_FILE.
    """
    mapping = load_conversion_table(
        conv_dir, TRANSSHIPMENT_CONVERSION_FILE, TRANSSHIPMENT_KEY_COL, TRANSSHIPMENT_VAL_COL
    )
    return _apply_pair_mapping_to_new_column(
        df,
        TRANSSHIPMENT_LOAD_PORT_COLUMN,
        TRANSSHIPMENT_DISCHARGE_PORT_COLUMN,
        mapping,
        TRANSSHIPMENT_TARGET_COLUMN,
        step="transshipment",
    )


# --------------------------------------------------------------------------- #
# Step: KARSI POZISYON NO -> three independent character-position edits to
# the SAME 13-character column, NOT a lookup-and-replace-whole-value step
# like every other step in this file
#
# Positions 1-3: customer_id (from ALICI, already obfuscated)
# Position 4:    random choice of E/W/S/N
# Positions 5-10: UNCHANGED
# Positions 11-13: region code (TUR/CAN/AUS), looked up by VARIS LIMANI's
#                  port_id against KARSI_REGION_CONVERSION_FILE
#
# See config.py's KARSI POZISYON NO section for the full business-rule
# writeup and ADR_013 for the underlying import-based-company insight.
#
# ORDER DEPENDENCY: must run after BOTH customer AND discharge_port.
#
# VALIDATION: any non-null value that isn't exactly KARSI_EXPECTED_LENGTH
# (13) characters hard-fails immediately -- the position-based rewrite
# below assumes that shape and would silently produce garbage on a
# differently-shaped value otherwise.
# --------------------------------------------------------------------------- #

def apply_karsi_pozisyon_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Rewrites KARSI POZISYON NO, reusing a PERSISTED assignment for any
    real value already seen in a previous run rather than recomputing it
    fresh every time. See KARSI_ASSIGNMENT_FILE in config.py and
    load_assignment_table()/save_assignment_table() above: the same real
    value must produce the same replacement across EVERY run, not just
    within one, since multiple containers on one booking legitimately
    share the same real KARSI POZISYON NO and must show the same
    replacement together -- today, and in any future day's file.

    The FIRST time a real value is ever seen (this run or a past one):
    positions 1-3 become that occurrence's customer_id, position 4
    becomes a random E/W/S/N, positions 5-10 are kept exactly as they
    were, and positions 11-13 become a region code derived from that
    occurrence's VARIS LIMANI port_id. That full 13-character result is
    persisted and reused verbatim on every later occurrence of the same
    real value -- this step does NOT re-validate that a recurring real
    value still matches the same customer/region on a later occurrence;
    confirmed 2026-07-30 that every duplicate in the current file already
    shares the same customer_id and discharge port, so this has not been
    an issue in practice.

    See the ORDER DEPENDENCY note above: both customer and discharge_port
    must already have run on this DataFrame.

    Raises ObfuscationValidationError if:
      - any non-null KARSI POZISYON NO value is not exactly
        KARSI_EXPECTED_LENGTH characters, or
      - a real value NOT already in the persisted assignment table has a
        null ALICI or VARIS LIMANI on its first occurrence (nothing to
        derive a first-time assignment from), or
      - a real value NOT already in the persisted assignment table has a
        VARIS LIMANI port_id with no entry in KARSI_REGION_CONVERSION_FILE.
    """
    region_map = load_conversion_table(
        conv_dir, KARSI_REGION_CONVERSION_FILE, KARSI_REGION_KEY_COL, KARSI_REGION_VAL_COL
    )
    assignments = load_assignment_table(conv_dir, KARSI_ASSIGNMENT_FILE)

    df[KARSI_POZISYON_COLUMN] = df[KARSI_POZISYON_COLUMN].astype(object)
    col = df[KARSI_POZISYON_COLUMN]
    customer_ids = df[KARSI_CUSTOMER_SOURCE_COLUMN]
    discharge_ports = df[KARSI_DISCHARGE_SOURCE_COLUMN]

    present = col.notna()

    lengths = col[present].astype(str).str.len()
    bad_length = col[present][lengths != KARSI_EXPECTED_LENGTH]
    if not bad_length.empty:
        raise ObfuscationValidationError(
            "karsi_pozisyon",
            {f"{KARSI_POZISYON_COLUMN} (expected length {KARSI_EXPECTED_LENGTH})": set(bad_length.unique())},
        )

    # One representative row per unique real value is enough to derive a
    # first-time assignment -- duplicates share the same customer/region
    # (see docstring above), so any occurrence works.
    present_cols = [KARSI_POZISYON_COLUMN, KARSI_CUSTOMER_SOURCE_COLUMN, KARSI_DISCHARGE_SOURCE_COLUMN]
    unique_occurrences = df.loc[present, present_cols].drop_duplicates(subset=[KARSI_POZISYON_COLUMN])
    new_occurrences = unique_occurrences[~unique_occurrences[KARSI_POZISYON_COLUMN].isin(assignments.keys())]

    if not new_occurrences.empty:
        missing_deps = new_occurrences[
            new_occurrences[KARSI_CUSTOMER_SOURCE_COLUMN].isna()
            | new_occurrences[KARSI_DISCHARGE_SOURCE_COLUMN].isna()
        ]
        if not missing_deps.empty:
            raise ObfuscationValidationError(
                "karsi_pozisyon",
                {
                    f"{KARSI_CUSTOMER_SOURCE_COLUMN} / {KARSI_DISCHARGE_SOURCE_COLUMN}": set(
                        missing_deps[KARSI_POZISYON_COLUMN].unique()
                    )
                },
            )

        region_keys = new_occurrences[KARSI_DISCHARGE_SOURCE_COLUMN].astype(int)
        regions = region_keys.map(region_map)
        unmatched_region = region_keys[regions.isna()]
        if not unmatched_region.empty:
            raise ObfuscationValidationError(
                "karsi_pozisyon", {KARSI_DISCHARGE_SOURCE_COLUMN: set(unmatched_region.unique())}
            )

        customer_prefix = new_occurrences[KARSI_CUSTOMER_SOURCE_COLUMN].astype(int).astype(str)
        too_long = customer_prefix[customer_prefix.str.len() > 3]
        if not too_long.empty:
            raise ObfuscationValidationError(
                "karsi_pozisyon",
                {f"{KARSI_CUSTOMER_SOURCE_COLUMN} (customer_id exceeds 3 digits)": set(too_long.unique())},
            )
        customer_prefix = customer_prefix.str.zfill(3)

        direction = pd.Series(
            [random.choice(KARSI_DIRECTION_CHOICES) for _ in range(len(new_occurrences))],
            index=new_occurrences.index,
        )
        middle = new_occurrences[KARSI_POZISYON_COLUMN].str[4:10]

        newly_assigned = customer_prefix + direction + middle + regions

        for real_value, assigned_value in zip(new_occurrences[KARSI_POZISYON_COLUMN], newly_assigned):
            assignments[real_value] = assigned_value

        save_assignment_table(conv_dir, KARSI_ASSIGNMENT_FILE, assignments)

    df.loc[present, KARSI_POZISYON_COLUMN] = col[present].map(assignments)

    return {KARSI_POZISYON_COLUMN: int(present.sum())}


# --------------------------------------------------------------------------- #
# Step: MB/L NO -> FULL replacement (not a position-edit, not order-
# dependent on any other obfuscation step)
#
# HAT ADI is never itself obfuscated by any other step, so this can run
# anywhere in OBFUSCATION_STEPS -- placed last for narrative clarity only.
#
# See config.py's MB/L NO section for the non-determinism note: the 8
# trailing digits are genuinely random per row, not derived from a lookup
# table like every other obfuscated column in this pipeline.
# --------------------------------------------------------------------------- #

def apply_mbl_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replaces MB/L NO with a PERSISTED assignment (carrier_code + 8 random
    digits), reusing whatever was assigned the first time a real value
    was ever seen (this run or a past one) rather than generating a
    fresh random suffix every time. Same rationale as
    apply_karsi_pozisyon_obfuscation() above: multiple rows can share the
    same real MB/L NO (confirmed 2026-07-30: always the same carrier
    across duplicates in the current file), and the same real bill of
    lading number recurring in a later day's file must get the SAME
    replacement, not a new one.

    Rows where MB/L NO is null are left completely untouched -- expected,
    not a gap: a booking can be firm before its MB/L NO is issued.

    Raises ObfuscationValidationError if a real value NOT already in the
    persisted assignment table has a HAT ADI with no entry in
    CARRIER_CONVERSION_FILE, or a null HAT ADI on its first occurrence.
    """
    mapping = load_conversion_table(conv_dir, CARRIER_CONVERSION_FILE, CARRIER_KEY_COL, CARRIER_VAL_COL)
    assignments = load_assignment_table(conv_dir, MBL_ASSIGNMENT_FILE)

    df[MBL_TARGET_COLUMN] = df[MBL_TARGET_COLUMN].astype(object)
    mbl_col = df[MBL_TARGET_COLUMN]
    present = mbl_col.notna()

    # One representative row per unique real value is enough to derive a
    # first-time assignment -- duplicates share the same carrier (see
    # docstring above), so any occurrence works.
    present_cols = [MBL_TARGET_COLUMN, MBL_CARRIER_SOURCE_COLUMN]
    unique_occurrences = df.loc[present, present_cols].drop_duplicates(subset=[MBL_TARGET_COLUMN])
    new_occurrences = unique_occurrences[~unique_occurrences[MBL_TARGET_COLUMN].isin(assignments.keys())]

    if not new_occurrences.empty:
        missing_carrier = new_occurrences[new_occurrences[MBL_CARRIER_SOURCE_COLUMN].isna()]
        if not missing_carrier.empty:
            raise ObfuscationValidationError(
                "mbl",
                {MBL_CARRIER_SOURCE_COLUMN: {"null on a first-time non-null MB/L NO row"}},
            )

        carrier_codes = new_occurrences[MBL_CARRIER_SOURCE_COLUMN].map(mapping)
        unmapped_mask = carrier_codes.isna()
        if unmapped_mask.any():
            unmapped_values = set(new_occurrences[MBL_CARRIER_SOURCE_COLUMN][unmapped_mask].unique())
            raise ObfuscationValidationError("mbl", {MBL_CARRIER_SOURCE_COLUMN: unmapped_values})

        digit_ceiling = 10 ** MBL_RANDOM_DIGIT_COUNT
        random_suffixes = pd.Series(
            [f"{random.randrange(digit_ceiling):0{MBL_RANDOM_DIGIT_COUNT}d}" for _ in range(len(new_occurrences))],
            index=new_occurrences.index,
        )

        newly_assigned = carrier_codes + random_suffixes

        for real_value, assigned_value in zip(new_occurrences[MBL_TARGET_COLUMN], newly_assigned):
            assignments[real_value] = assigned_value

        save_assignment_table(conv_dir, MBL_ASSIGNMENT_FILE, assignments)

    df.loc[present, MBL_TARGET_COLUMN] = mbl_col[present].map(assignments)

    return {MBL_TARGET_COLUMN: int(present.sum())}


# --------------------------------------------------------------------------- #
# Step: SEFER NO -> digit-only randomization (not a lookup, not order-
# dependent on any other obfuscation step)
#
# Every digit character is replaced with a random digit; every letter is
# left completely unchanged, regardless of position. See config.py's
# SEFER NO section for the full rationale -- why no letter is ever
# touched, and why duplicate real values (which do NOT always represent
# the same underlying voyage, unlike KARSI POZISYON NO/MB-L NO) still get
# one consistent replacement per real string.
# --------------------------------------------------------------------------- #

def apply_sefer_no_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Rewrites SEFER NO, reusing a PERSISTED assignment for any real value
    already seen in a previous run rather than recomputing it fresh
    every time. Same cross-run consistency requirement as
    KARSI POZISYON NO and MB/L NO -- see SEFER_NO_ASSIGNMENT_FILE in
    config.py and load_assignment_table()/save_assignment_table() above.

    The FIRST time a real value is ever seen (this run or a past one):
    every digit character (0-9) is replaced with a random digit; every
    space character is replaced with '/', matching customary voyage-
    number notation (added 2026-08-10, per Tolga); every other character
    (every letter, and any other punctuation) is left exactly as it was,
    regardless of position -- see config.py's SEFER NO section for why no
    letter is ever touched (the real data's format is too heterogeneous
    to reliably tell a genuine direction indicator apart from a letter
    that merely happens to be N/S/E/W as part of an unrelated
    carrier-prefix code).

    The space-to-'/' rule is forward-only, not retroactive: it applies
    only when generating a NEW assignment. Real values that already had a
    persisted assignment before 2026-08-10 keep whatever they were
    already assigned, spaces included -- confirmed with Tolga rather than
    silently rewritten, since only 2 such values existed at the time this
    rule was added, one of which ("MSC CARPAT") is [vessel] name that
    landed in this column by a data-quality accident, not a genuine
    voyage number, and is expected to self-correct in a future day's
    file rather than being fixed here.

    Unlike KARSI POZISYON NO/MB-L NO, a duplicate real value does NOT
    reliably mean the same underlying voyage -- voyage numbers recur
    across different vessels/carriers over time. This function still
    assigns one consistent replacement per real string regardless, per
    explicit instruction; it does not attempt to detect or warn about
    this.

    Rows where SEFER NO is null are left completely untouched.

    Never raises ObfuscationValidationError -- there is no external
    reference table for SEFER NO to validate against; any non-null
    string is a valid input.
    """
    assignments = load_assignment_table(conv_dir, SEFER_NO_ASSIGNMENT_FILE)

    df[SEFER_NO_COLUMN] = df[SEFER_NO_COLUMN].astype(object)
    col = df[SEFER_NO_COLUMN]
    present = col.notna()

    unique_values = col[present].unique()
    new_values = [v for v in unique_values if v not in assignments]

    if new_values:
        for real_value in new_values:
            assignments[real_value] = "".join(
                random.choice("0123456789") if ch.isdigit()
                else "/" if ch == " "
                else ch
                for ch in real_value
            )
        save_assignment_table(conv_dir, SEFER_NO_ASSIGNMENT_FILE, assignments)

    df.loc[present, SEFER_NO_COLUMN] = col[present].map(assignments)

    return {SEFER_NO_COLUMN: int(present.sum())}


# --------------------------------------------------------------------------- #
# Step: Status (DURUM ADI) -> core.cargo_status.status_code_id
#
# Column: DURUM ADI
# Table:  config.STATUS_CONVERSION_FILE (erp_status_truncated ->
#         cargo_status_id)
#
# Same shape as apply_vendor_obfuscation()/apply_customer_obfuscation()/
# apply_vessel_obfuscation() above -- a static, hand-curated conversion
# table, hard-fail on any unmapped value. NOT a decoy-identity
# substitution like those three -- there's nothing to anonymize about a
# processing status. See config.py's DURUM ADI section for the full
# rationale and the 2026-08-11 source-file correction this table was
# rebuilt from.
# --------------------------------------------------------------------------- #

def apply_status_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace status-text values in STATUS_OBFUSCATION_COLUMNS (DURUM ADI)
    with their core.cargo_status status_code_id, per
    config.STATUS_CONVERSION_FILE.

    Raises ObfuscationValidationError if any value in this column has no
    entry in the conversion table.
    """
    mapping = load_conversion_table(
        conv_dir, STATUS_CONVERSION_FILE, STATUS_KEY_COL, STATUS_VAL_COL
    )
    return _apply_mapping_to_columns(df, STATUS_OBFUSCATION_COLUMNS, mapping, step="status")


# --------------------------------------------------------------------------- #
# Step: Mother carrier code (HAT ADI) -> core.carrier.carrier_code, HARD
# ORDER DEPENDENCY -- MUST run AFTER mbl, the opposite direction from
# most order dependencies in this pipeline
#
# Column: HAT ADI
# Table:  config.MOTHER_CARRIER_CONVERSION_FILE -- the SAME conversion
#         table CARRIER_/LOAD_PORT_AGENT_ above use (erp_carrier_name ->
#         carrier_code).
#
# NOT a decoy substitution -- like CARRIER_/MB-L NO/LOAD_PORT_AGENT_,
# replaces real carrier text with the REAL carrier_code identifying that
# real company. See config.py's MOTHER CARRIER CODE section for the full
# rationale, including why this was missing until 2026-08-18 despite
# core.carrier/core.mother_carrier_view existing since early in this
# project specifically for this field.
#
# CRITICAL: apply_mbl_obfuscation() reads HAT ADI EXPECTING REAL TEXT (its
# own lookup key into the same conversion table). This step overwrites
# that same column. If this step ran before mbl, mbl would try to look up
# an already-converted carrier_code as if it were a real name and
# hard-fail on every row. This step is placed LAST in OBFUSCATION_STEPS,
# after mbl, specifically to avoid that -- do not reorder it earlier.
# --------------------------------------------------------------------------- #

def apply_mother_carrier_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace carrier-name values in MOTHER_CARRIER_OBFUSCATION_COLUMNS
    (HAT ADI) with their real core.carrier carrier_code, per
    config.MOTHER_CARRIER_CONVERSION_FILE.

    MUST run after apply_mbl_obfuscation() in OBFUSCATION_STEPS -- see
    this function's section comment above and config.py's MOTHER CARRIER
    CODE section for why. apply_mbl_obfuscation() reads HAT ADI as its
    own lookup key and must see the real, un-obfuscated text.

    Raises ObfuscationValidationError if any value in this column has no
    entry in the conversion table.
    """
    mapping = load_conversion_table(
        conv_dir, MOTHER_CARRIER_CONVERSION_FILE, MOTHER_CARRIER_KEY_COL, MOTHER_CARRIER_VAL_COL
    )
    return _apply_mapping_to_columns(
        df, MOTHER_CARRIER_OBFUSCATION_COLUMNS, mapping, step="mother_carrier"
    )


# --------------------------------------------------------------------------- #
# Step: Container type (KONTEYNER TIPI) -> real ISO 6346 size/type code,
# COMPOSITE-KEY lookup on a bucket computed from the raw container
# counts, OCEAN-ONLY, NOT order-dependent on any other obfuscation step
#
# Column: KONTEYNER TIPI (holds a plain business term -- DRY VAN / HIGH
#         CUBE / REEFER / STANDARD -- not an ISO code)
# Table:  config.CONTAINER_TYPE_CONVERSION_FILE
#         ("{size_bucket}_{container_type}" -> iso_container_code)
#
# See config.py's CONTAINER TYPE section for the full rationale,
# including why the full ISO 6346 standard was considered and rejected
# as over-engineering in favor of this small, curated 8-row table.
#
# NOT the same concern as check_container_type_warnings() (duplicated in
# both Ocean runners) -- that function reports data-quality conditions
# on rows with a mismatched count/type combination; this function only
# ever touches rows where a size bucket AND a container_type both exist,
# and leaves everything else untouched.
# --------------------------------------------------------------------------- #

def apply_container_type_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Resolves KONTEYNER TIPI from a plain business term to its real ISO
    6346 size/type code, per config.CONTAINER_TYPE_CONVERSION_FILE.

    size_bucket is computed per-row from CONTAINER_20FT_COLUMN/
    CONTAINER_40FT_COLUMN ("20 KONTEYNER ADEDI"/"40 KONTEYNER ADEDI"),
    NOT read from any column -- "20FT" if the 20ft count is > 0 and the
    40ft count is 0; "40FT" if the 40ft count is > 0, whether alone or
    mixed with a 20ft count (confirmed 2026-09-16: a mixed booking is
    treated as 40FT). A fractional count (e.g. 0.25, signaling an LCL
    shipment) rounds UP for this classification decision only -- the
    stored count columns themselves are never modified by this rule.

    ZERO-COUNT IMPUTATION (revised 2026-09-25, TEU-derived formula
    replacing the earlier flat count=1 assumption -- see config.py's
    CONTAINER TYPE section for the full empirical justification): a row
    where BOTH counts are genuinely 0 but KONTEYNER TIPI is populated is
    a confirmed, legitimate case, not a data-quality gap -- the count
    was simply never recorded even though real cargo existed. Before
    computing size_bucket, such a row has its count derived from
    CONTAINER_TEU_COLUMN ("TEU"):

        if TEU % 2 == 0: 40_ft_container = TEU / 2   (20ft stays 0)
        else:            20_ft_container = 1, 40_ft_container = (TEU-1)/2

    Unlike the LCL rounding rule below, this PERMANENTLY MUTATES the
    stored count column -- the fact table should reflect a real
    container count, not just an internal classification aid. The
    normal lookup logic then picks up the now-imputed count and
    resolves the ISO code exactly as it would for any genuinely-
    recorded count. This formula's scope is DELIBERATELY NARROW to
    exactly this case -- see config.py's own section for why it is NOT
    safe to apply more generally (a given TEU total does not uniquely
    determine a size split once genuine mixed 20ft+40ft combinations
    exist, which real data confirms happens).

    Rows where container_type is EMPTY and TEU is also 0/null (i.e.
    truly no workable container information at all) never reach this
    function -- they are dropped entirely during Phase 0, see
    data_aggregator.py's _apply_business_filters().

    A null KONTEYNER TIPI on a row with both counts at 0 is left
    completely untouched -- this remains the normal, unremarkable case
    (no container recorded, no type recorded), not something this step
    or check_container_type_warnings() flags.

    Raises ObfuscationValidationError if any row with BOTH a size bucket
    and a non-null KONTEYNER TIPI produces a composite key with no entry
    in the conversion table (i.e. KONTEYNER TIPI is not one of the four
    known terms) -- confirmed 2026-09-16, same hard-fail policy as every
    other static-table step.
    """
    mapping = load_conversion_table(
        conv_dir, CONTAINER_TYPE_CONVERSION_FILE, CONTAINER_TYPE_KEY_COL, CONTAINER_TYPE_VAL_COL
    )

    df[CONTAINER_TYPE_COLUMN] = df[CONTAINER_TYPE_COLUMN].astype(object)

    twenty = pd.to_numeric(df[CONTAINER_20FT_COLUMN], errors="coerce").fillna(0)
    forty = pd.to_numeric(df[CONTAINER_40FT_COLUMN], errors="coerce").fillna(0)

    # ZERO-COUNT IMPUTATION -- see docstring. Runs BEFORE size_bucket is
    # computed, and MUTATES the stored count columns directly (unlike
    # the LCL rounding below, which never touches them). TEU-derived,
    # replacing the earlier flat count=1 assumption.
    both_zero = (twenty == 0) & (forty == 0)
    needs_imputation = both_zero & df[CONTAINER_TYPE_COLUMN].notna()

    teu = pd.to_numeric(df[CONTAINER_TEU_COLUMN], errors="coerce").fillna(0)
    even_teu = needs_imputation & (teu % 2 == 0)
    odd_teu = needs_imputation & (teu % 2 != 0)

    df.loc[even_teu, CONTAINER_40FT_COLUMN] = teu[even_teu] / 2
    df.loc[odd_teu, CONTAINER_20FT_COLUMN] = 1
    df.loc[odd_teu, CONTAINER_40FT_COLUMN] = (teu[odd_teu] - 1) / 2

    imputed_count = int(needs_imputation.sum())

    # Re-read counts, now reflecting any imputation just applied.
    twenty = pd.to_numeric(df[CONTAINER_20FT_COLUMN], errors="coerce").fillna(0)
    forty = pd.to_numeric(df[CONTAINER_40FT_COLUMN], errors="coerce").fillna(0)

    # Round UP for size-bucket classification only -- 0.25 (LCL) counts
    # as "present". CONTAINER_20FT_COLUMN/CONTAINER_40FT_COLUMN are
    # never touched by THIS rule (the imputation above is separate).
    twenty_rounded = np.ceil(twenty)
    forty_rounded = np.ceil(forty)

    size_bucket = pd.Series("", index=df.index)
    size_bucket[(twenty_rounded > 0) & (forty_rounded == 0)] = "20FT"
    size_bucket[forty_rounded > 0] = "40FT"  # 40ft-only OR mixed -> 40FT
    # Rows with both counts still at 0 (i.e. container_type was null,
    # so no imputation applied) keep an empty size_bucket -- no lookup
    # is attempted for those rows.

    lookup_mask = (size_bucket != "") & df[CONTAINER_TYPE_COLUMN].notna()
    composite_key = size_bucket[lookup_mask] + "_" + df.loc[lookup_mask, CONTAINER_TYPE_COLUMN].astype(str)

    resolved = composite_key.map(mapping)
    unmapped_mask = resolved.isna()
    if unmapped_mask.any():
        unmapped_values = set(df.loc[lookup_mask, CONTAINER_TYPE_COLUMN][unmapped_mask].unique())
        raise ObfuscationValidationError(
            "container_type",
            {CONTAINER_TYPE_COLUMN: unmapped_values},
        )

    df.loc[lookup_mask, CONTAINER_TYPE_COLUMN] = resolved

    return {CONTAINER_TYPE_COLUMN: int(lookup_mask.sum()), "20_40_KONTEYNER_ADEDI (imputed)": imputed_count}


# --------------------------------------------------------------------------- #
# OUTPUT-STAGE COLUMN RENAME -- NOT part of OBFUSCATION_STEPS, NOT looped
# over automatically. The deliberate LAST transformation, called
# EXPLICITLY by run_phase1_obfuscation.py after every OBFUSCATION_STEPS
# entry has already run.
#
# Why this lives here (obfuscation_engine.py) rather than in the runner:
# run_phase1_obfuscation.py's own module docstring states "Zero business
# logic lives here... ALL handled by obfuscation_engine.py" -- this
# function is that logic. Why it is NOT added to OBFUSCATION_STEPS: every
# other step in that list replaces VALUES within columns that already
# exist (transshipment's one new column aside); this function
# restructures the DataFrame's entire column NAME/SET wholesale, a
# fundamentally different kind of operation that belongs as its own
# explicit, visible call in the runner, not hidden inside a generic loop.
#
# See config.py's OUTPUT-STAGE COLUMN RENAME section for the full
# rationale and the 2026-08-18 drift audit that finalized every target
# name below.
# --------------------------------------------------------------------------- #

def apply_output_stage_rename(
    df: pd.DataFrame,
    conv_dir: Path,
) -> pd.DataFrame:
    """
    The deliberate LAST transformation before Phase 1 output is written.
    Drops every column mapped to config.COLUMN_RENAME_DROP_MARKER
    ("DROP") and renames every other column from its raw Turkish/source
    name to its final canonical English name, per
    config.COLUMN_RENAME_FILE.

    Returns a NEW DataFrame (unlike every apply_*_obfuscation() function
    above, which mutate df in place) -- a rename-and-drop is naturally a
    whole-DataFrame operation in pandas, not a per-cell one.

    Raises ValueError if:
      - df has a column with NO entry in COLUMN_RENAME_FILE (schema
        drift -- a new raw column appeared upstream that this table
        doesn't know about), or
      - COLUMN_RENAME_FILE expects a column (any entry, DROP or not)
        that is NOT actually present in df (a raw column disappeared or
        was renamed upstream).
    Both are treated as equally serious -- a silently dropped or
    silently unrenamed column would defeat the entire point of this
    step.
    """
    rename_map = load_conversion_table(
        conv_dir, COLUMN_RENAME_FILE, COLUMN_RENAME_KEY_COL, COLUMN_RENAME_VAL_COL
    )

    df_columns = set(df.columns)
    map_columns = set(rename_map.keys())

    unexpected = df_columns - map_columns
    if unexpected:
        raise ValueError(
            f"[output_stage_rename] Column(s) present in data but missing from "
            f"{COLUMN_RENAME_FILE}: {sorted(unexpected)}"
        )

    missing = map_columns - df_columns
    if missing:
        raise ValueError(
            f"[output_stage_rename] Column(s) expected per {COLUMN_RENAME_FILE} "
            f"but missing from data: {sorted(missing)}"
        )

    to_drop = [raw for raw, target in rename_map.items() if target == COLUMN_RENAME_DROP_MARKER]
    to_rename = {raw: target for raw, target in rename_map.items() if target != COLUMN_RENAME_DROP_MARKER}

    df = df.drop(columns=to_drop)
    df = df.rename(columns=to_rename)
    return df


# =============================================================================
# AIR-SPECIFIC STEPS -- everything below is unique to Air, either because
# the mechanism itself is different (mawb, the two airport steps,
# air_karsi_pozisyon, air_carrier) or because the target column name
# differs from Ocean's even though the underlying logic is identical
# (air_karsi_pozisyon targets KARSI YUK NO, not KARSI POZISYON NO).
# Fields that are identical in BOTH raw column name and mechanism
# (vendor, customer, staff, operations_branch, job_type, status,
# sefer_no) are NOT redefined here -- see AIR_OBFUSCATION_STEPS below,
# which reuses those Ocean functions directly.
# =============================================================================

# --------------------------------------------------------------------------- #
# Step: MAWB NO -> FULL replacement, digit-only randomization, PERSISTED
# assignment, NOT order-dependent on any other obfuscation step
#
# Unlike MB/L NO, there is no carrier-code prefix -- confirmed 2026-09-03
# that real MAWB NO values carry no information derived from HAVAYOLU.
# Every digit character is replaced with a random digit; every other
# character is left completely unchanged, same defensive approach as
# SEFER NO even though every real value observed so far is pure digits.
# --------------------------------------------------------------------------- #

def apply_mawb_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Rewrites MAWB NO, reusing a PERSISTED assignment for any real value
    already seen in a previous run rather than recomputing it fresh
    every time -- same cross-run consistency requirement as SEFER NO/
    KARSI POZISYON NO/MB-L NO. Confirmed 2026-09-03: if the same real
    MAWB NO appears on more than one row (a Master AirWay Bill
    consolidating multiple House AWBs), every occurrence must get the
    SAME assigned replacement.

    Every digit character (0-9) is replaced with a random digit; every
    other character is left exactly as it was, regardless of position --
    same defensive, no-letters-touched approach as SEFER_NO_COLUMN, even
    though real MAWB NO values observed so far are pure digit strings
    with no letters or punctuation at all.

    Rows where MAWB NO is null are left completely untouched.

    Never raises ObfuscationValidationError -- there is no external
    reference table for MAWB NO to validate against; any non-null string
    is a valid input.
    """
    assignments = load_assignment_table(conv_dir, AIR_MAWB_ASSIGNMENT_FILE)

    df[AIR_MAWB_COLUMN] = df[AIR_MAWB_COLUMN].astype(object)
    col = df[AIR_MAWB_COLUMN]
    present = col.notna()

    unique_values = col[present].unique()
    new_values = [v for v in unique_values if v not in assignments]

    if new_values:
        for real_value in new_values:
            assignments[real_value] = "".join(
                random.choice("0123456789") if ch.isdigit() else ch
                for ch in str(real_value)
            )
        save_assignment_table(conv_dir, AIR_MAWB_ASSIGNMENT_FILE, assignments)

    df.loc[present, AIR_MAWB_COLUMN] = col[present].map(assignments)

    return {AIR_MAWB_COLUMN: int(present.sum())}


# --------------------------------------------------------------------------- #
# Step: HAVAYOLU -> core.carrier.carrier_code, NOT order-dependent on any
# other Air obfuscation step
#
# Confirmed 2026-09-04: reversing the earlier "no reason to obfuscate"
# decision -- HAVAYOLU must resolve to a real carrier_code so it can
# actually join against core.carrier. Uses the SAME conversion table as
# Ocean's mother_carrier step (CARRIER_CONVERSION_FILE/CARRIER_KEY_COL/
# CARRIER_VAL_COL). Written as a separate function rather than reusing
# apply_mother_carrier_obfuscation() directly, since that function's
# target column (HAT ADI) is hardcoded, not parameterized.
#
# YURT DISI ACENTE, which previously copied this column's value, was
# REMOVED entirely the same day (2026-09-04) -- Tolga decided Air
# shipments don't need that field at all, dropped rather than obfuscated.
# --------------------------------------------------------------------------- #

def apply_air_carrier_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace HAVAYOLU's real airline name with its real core.carrier
    carrier_code, per config.CARRIER_CONVERSION_FILE -- the SAME table
    Ocean's mother_carrier step uses.

    Raises ObfuscationValidationError if any value in HAVAYOLU has no
    entry in the conversion table.
    """
    mapping = load_conversion_table(
        conv_dir, CARRIER_CONVERSION_FILE, CARRIER_KEY_COL, CARRIER_VAL_COL
    )
    return _apply_mapping_to_columns(
        df, AIR_CARRIER_OBFUSCATION_COLUMNS, mapping, step="air_carrier"
    )


# --------------------------------------------------------------------------- #
# Step: Load airport -> derived from vendor_id, NOT from CIKIS LIMANI's
# own text
#
# Key column:    GONDERICI (must already hold vendor_id -- see ORDER
#                DEPENDENCY below)
# Target column: CIKIS LIMANI
# Table:         config.AIR_LOAD_PORT_CONVERSION_FILE (vendor_id -> port_id)
#
# Mirrors apply_load_port_obfuscation() exactly, using the SAME
# _apply_mapping_key_to_target() helper -- the only difference is a
# separate, airport-specific conversion table, since Ocean's
# ConversionTable-VendorLoadPort.csv only covers seaports.
#
# ORDER DEPENDENCY: this step MUST run after the vendor step, same rule
# as apply_load_port_obfuscation().
# --------------------------------------------------------------------------- #

def apply_air_load_port_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace CIKIS LIMANI (departure airport) with its location_id,
    looked up by the vendor_id already present in GONDERICI -- not by
    CIKIS LIMANI's own original text. See the ORDER DEPENDENCY note
    above: the vendor step must already have run on this DataFrame.

    Raises ObfuscationValidationError if any non-null GONDERICI value
    (vendor_id) has no entry in AIR_LOAD_PORT_CONVERSION_FILE.
    """
    mapping = load_conversion_table(
        conv_dir, AIR_LOAD_PORT_CONVERSION_FILE, AIR_LOAD_PORT_KEY_COL, AIR_LOAD_PORT_VAL_COL
    )
    return _apply_mapping_key_to_target(
        df, AIR_LOAD_PORT_KEY_COLUMN, AIR_LOAD_PORT_TARGET_COLUMN, mapping, step="air_load_port"
    )


# --------------------------------------------------------------------------- #
# Step: Discharge airport -> derived from consignee_id, NOT from VARIS
# LIMANI's own text
#
# Key column:    ALICI (must already hold consignee_id -- see ORDER
#                DEPENDENCY below)
# Target column: VARIS LIMANI
# Table:         config.AIR_DISCHARGE_PORT_CONVERSION_FILE
#                (consignee_id -> port_id)
#
# Mirrors apply_air_load_port_obfuscation() above, receiving side.
# ORDER DEPENDENCY: this step MUST run after the customer step.
# --------------------------------------------------------------------------- #

def apply_air_discharge_port_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Replace VARIS LIMANI (arrival airport) with its location_id, looked
    up by the consignee_id already present in ALICI -- not by VARIS
    LIMANI's own original text. See the ORDER DEPENDENCY note above: the
    customer step must already have run on this DataFrame.

    Raises ObfuscationValidationError if any non-null ALICI value
    (consignee_id) has no entry in AIR_DISCHARGE_PORT_CONVERSION_FILE.
    """
    mapping = load_conversion_table(
        conv_dir, AIR_DISCHARGE_PORT_CONVERSION_FILE, AIR_DISCHARGE_PORT_KEY_COL, AIR_DISCHARGE_PORT_VAL_COL
    )
    return _apply_mapping_key_to_target(
        df, AIR_DISCHARGE_PORT_KEY_COLUMN, AIR_DISCHARGE_PORT_TARGET_COLUMN, mapping, step="air_discharge_port"
    )


# --------------------------------------------------------------------------- #
# Step: KARSI YUK NO -> Air's exact counterpart to apply_karsi_pozisyon_
# obfuscation() above -- IDENTICAL mechanism, DIFFERENT target column
#
# Confirmed 2026-09-03 the underlying logic is exactly the same as
# Ocean's KARSI POZISYON NO (see that function's docstring for the full
# rewrite rules), reusing every shared KARSI_* constant directly
# (KARSI_EXPECTED_LENGTH, KARSI_CUSTOMER_SOURCE_COLUMN,
# KARSI_DISCHARGE_SOURCE_COLUMN, KARSI_DIRECTION_CHOICES,
# KARSI_REGION_CONVERSION_FILE/KEY_COL/VAL_COL). Only the target column
# (KARSI YUK NO, not KARSI POZISYON NO) and the assignment file
# (AIR_KARSI_ASSIGNMENT_FILE, kept fully isolated from Ocean's) differ.
# Written as a SEPARATE function rather than refactoring
# apply_karsi_pozisyon_obfuscation() into a shared parameterized helper,
# to avoid any risk of regression in that proven, working Ocean function.
#
# ORDER DEPENDENCY: this step MUST run after BOTH customer AND
# air_discharge_port, same rule as Ocean's karsi_pozisyon.
# --------------------------------------------------------------------------- #

def apply_air_karsi_pozisyon_obfuscation(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Air's exact counterpart to apply_karsi_pozisyon_obfuscation() above --
    see that function's docstring for the full rewrite rules (positions
    1-3 become consignee_id, position 4 a random direction letter,
    positions 5-10 unchanged, positions 11-13 a region code). Operates on
    KARSI YUK NO instead of KARSI POZISYON NO, using a separate persisted
    assignment file (AIR_KARSI_ASSIGNMENT_FILE).

    See the ORDER DEPENDENCY note above: both customer and
    air_discharge_port must already have run on this DataFrame.

    Raises ObfuscationValidationError under the same conditions as
    apply_karsi_pozisyon_obfuscation() -- see that function's docstring.
    """
    region_map = load_conversion_table(
        conv_dir, KARSI_REGION_CONVERSION_FILE, KARSI_REGION_KEY_COL, KARSI_REGION_VAL_COL
    )
    assignments = load_assignment_table(conv_dir, AIR_KARSI_ASSIGNMENT_FILE)

    df[AIR_KARSI_POZISYON_COLUMN] = df[AIR_KARSI_POZISYON_COLUMN].astype(object)
    col = df[AIR_KARSI_POZISYON_COLUMN]
    customer_ids = df[KARSI_CUSTOMER_SOURCE_COLUMN]
    discharge_ports = df[KARSI_DISCHARGE_SOURCE_COLUMN]

    present = col.notna()

    lengths = col[present].astype(str).str.len()
    bad_length = col[present][lengths != KARSI_EXPECTED_LENGTH]
    if not bad_length.empty:
        raise ObfuscationValidationError(
            "air_karsi_pozisyon",
            {f"{AIR_KARSI_POZISYON_COLUMN} (expected length {KARSI_EXPECTED_LENGTH})": set(bad_length.unique())},
        )

    present_cols = [AIR_KARSI_POZISYON_COLUMN, KARSI_CUSTOMER_SOURCE_COLUMN, KARSI_DISCHARGE_SOURCE_COLUMN]
    unique_occurrences = df.loc[present, present_cols].drop_duplicates(subset=[AIR_KARSI_POZISYON_COLUMN])
    new_occurrences = unique_occurrences[~unique_occurrences[AIR_KARSI_POZISYON_COLUMN].isin(assignments.keys())]

    if not new_occurrences.empty:
        missing_deps = new_occurrences[
            new_occurrences[KARSI_CUSTOMER_SOURCE_COLUMN].isna()
            | new_occurrences[KARSI_DISCHARGE_SOURCE_COLUMN].isna()
        ]
        if not missing_deps.empty:
            raise ObfuscationValidationError(
                "air_karsi_pozisyon",
                {
                    f"{KARSI_CUSTOMER_SOURCE_COLUMN} / {KARSI_DISCHARGE_SOURCE_COLUMN}": set(
                        missing_deps[AIR_KARSI_POZISYON_COLUMN].unique()
                    )
                },
            )

        region_keys = new_occurrences[KARSI_DISCHARGE_SOURCE_COLUMN].astype(int)
        regions = region_keys.map(region_map)
        unmatched_region = region_keys[regions.isna()]
        if not unmatched_region.empty:
            raise ObfuscationValidationError(
                "air_karsi_pozisyon", {KARSI_DISCHARGE_SOURCE_COLUMN: set(unmatched_region.unique())}
            )

        customer_prefix = new_occurrences[KARSI_CUSTOMER_SOURCE_COLUMN].astype(int).astype(str)
        too_long = customer_prefix[customer_prefix.str.len() > 3]
        if not too_long.empty:
            raise ObfuscationValidationError(
                "air_karsi_pozisyon",
                {f"{KARSI_CUSTOMER_SOURCE_COLUMN} (customer_id exceeds 3 digits)": set(too_long.unique())},
            )
        customer_prefix = customer_prefix.str.zfill(3)

        direction = pd.Series(
            [random.choice(KARSI_DIRECTION_CHOICES) for _ in range(len(new_occurrences))],
            index=new_occurrences.index,
        )
        middle = new_occurrences[AIR_KARSI_POZISYON_COLUMN].str[4:10]

        newly_assigned = customer_prefix + direction + middle + regions

        for real_value, assigned_value in zip(new_occurrences[AIR_KARSI_POZISYON_COLUMN], newly_assigned):
            assignments[real_value] = assigned_value

        save_assignment_table(conv_dir, AIR_KARSI_ASSIGNMENT_FILE, assignments)

    df.loc[present, AIR_KARSI_POZISYON_COLUMN] = col[present].map(assignments)

    return {AIR_KARSI_POZISYON_COLUMN: int(present.sum())}


# --------------------------------------------------------------------------- #
# AIR step registry -- mirrors OBFUSCATION_STEPS below but for Air files.
# run_phase1_air_obfuscation.py iterates THIS list, not OBFUSCATION_STEPS.
#
# REUSED DIRECTLY from Ocean (identical raw column name AND mechanism):
# vendor, customer, staff, operations_branch, job_type, status, sefer_no.
#
# AIR-SPECIFIC (new functions above): mawb, air_load_port,
# air_discharge_port, air_karsi_pozisyon, air_carrier.
#
# NOT INCLUDED, deliberately: vessel (no vessel concept in air freight),
# load_port_agent/discharge_port_agent (Air has no local/overseas agent
# pair the way Ocean does -- YURT DISI ACENTE was removed entirely
# 2026-09-04, not obfuscated), final_destination (no NIHAI VARIS YERI
# equivalent in AIR_EXPECTED_COLUMNS), transshipment (no TRANSSHIPMENT
# PORT concept defined for air as of 2026-09-04).
#
# ORDER MATTERS for air_load_port (after vendor), air_discharge_port
# (after customer), and air_karsi_pozisyon (after BOTH customer and
# air_discharge_port) -- same rules as their Ocean counterparts. mawb and
# air_carrier have no order dependency -- unlike Ocean's HAT ADI/MB-L NO,
# MAWB NO carries no information derived from the airline name (confirmed
# 2026-09-03), so air_carrier does not need mother_carrier's reverse
# ordering constraint.
# --------------------------------------------------------------------------- #

AIR_OBFUSCATION_STEPS = [
    ("vendor", apply_vendor_obfuscation),
    ("customer", apply_customer_obfuscation),
    ("staff", apply_staff_obfuscation),
    ("operations_branch", apply_operations_branch_obfuscation),
    ("job_type", apply_job_type_obfuscation),
    ("air_load_port", apply_air_load_port_obfuscation),
    ("air_discharge_port", apply_air_discharge_port_obfuscation),
    ("air_karsi_pozisyon", apply_air_karsi_pozisyon_obfuscation),
    ("mawb", apply_mawb_obfuscation),
    ("sefer_no", apply_sefer_no_obfuscation),
    ("air_carrier", apply_air_carrier_obfuscation),
    ("status", apply_status_obfuscation),
]


# --------------------------------------------------------------------------- #
# AIR OUTPUT-STAGE COLUMN RENAME -- Air's counterpart to
# apply_output_stage_rename() above. NOT part of AIR_OBFUSCATION_STEPS,
# called explicitly by run_phase1_air_obfuscation.py, same reasoning as
# Ocean's version. Written as a SEPARATE function rather than
# parameterizing apply_output_stage_rename() -- that function hardcodes
# config.COLUMN_RENAME_FILE internally, so it cannot be reused as-is for
# config.AIR_COLUMN_RENAME_FILE without either modifying the proven,
# working Ocean function (risking regression) or adding a conv_dir-
# selectable filename parameter neither runner currently needs.
# --------------------------------------------------------------------------- #

def apply_air_output_stage_rename(
    df: pd.DataFrame,
    conv_dir: Path,
) -> pd.DataFrame:
    """
    Air's counterpart to apply_output_stage_rename() above -- see that
    function's docstring for the full behavior (drops every column
    mapped to "DROP", renames every other column, raises ValueError on
    any schema drift in either direction). Reads
    config.AIR_COLUMN_RENAME_FILE instead of config.COLUMN_RENAME_FILE.
    """
    rename_map = load_conversion_table(
        conv_dir, AIR_COLUMN_RENAME_FILE, COLUMN_RENAME_KEY_COL, COLUMN_RENAME_VAL_COL
    )

    df_columns = set(df.columns)
    map_columns = set(rename_map.keys())

    unexpected = df_columns - map_columns
    if unexpected:
        raise ValueError(
            f"[air_output_stage_rename] Column(s) present in data but missing from "
            f"{AIR_COLUMN_RENAME_FILE}: {sorted(unexpected)}"
        )

    missing = map_columns - df_columns
    if missing:
        raise ValueError(
            f"[air_output_stage_rename] Column(s) expected per {AIR_COLUMN_RENAME_FILE} "
            f"but missing from data: {sorted(missing)}"
        )

    to_drop = [raw for raw, target in rename_map.items() if target == COLUMN_RENAME_DROP_MARKER]
    to_rename = {raw: target for raw, target in rename_map.items() if target != COLUMN_RENAME_DROP_MARKER}

    df = df.drop(columns=to_drop)
    df = df.rename(columns=to_rename)
    return df


# --------------------------------------------------------------------------- #
# SHIPMENT_ID -- fact table primary key, SHARED between Ocean and Air,
# NOT part of either OBFUSCATION_STEPS or AIR_OBFUSCATION_STEPS. Must be
# called EXPLICITLY by both runners, AFTER their respective output-stage
# rename -- same reasoning as the rename functions above: this reads
# cargo_id/position_id/booking_date by their FINAL renamed names, and
# ADDS a new column rather than replacing values in an existing one.
#
# See config.py's SHIPMENT_ID section and ADR 016
# (07_Documentation/Architecture/) for the full design record -- this
# function implements that ADR, not a new design decision on its own.
# --------------------------------------------------------------------------- #

def generate_shipment_id(df: pd.DataFrame, conv_dir: Path) -> dict[str, int]:
    """
    Computes and adds SHIPMENT_ID_COLUMN ("shipment_id") to df, per ADR
    016 (revised 2026-09-09): shipment_id = year * 10^10 + cargo_id *
    10^5 + position_id, where year defaults to
    SHIPMENT_ID_YEAR_SOURCE_COLUMN's ("booking_date", i.e. ACILIS_TARIHI)
    own calendar year, UNLESS an override exists in
    SHIPMENT_ID_YEAR_OVERRIDE_FILE for that row's cargo_id -- see ADR
    016's Collision resolution mechanism and config.py's YEAR-OVERRIDE
    CONVERSION TABLE section.

    MUST run AFTER the output-stage rename (Ocean:
    apply_output_stage_rename(); Air: apply_air_output_stage_rename()) --
    reads cargo_id/position_id/booking_date by their FINAL renamed
    names. Shared between Ocean and Air: the formula and every rule
    below is identical for both, since both modes' rename steps produce
    the same three column names.

    HARD-FAILS (raises ObfuscationValidationError) if:
      - SHIPMENT_ID_YEAR_SOURCE_COLUMN is null for any row -- a
        shipment_id cannot be computed without a year source. Confirmed
        2026-09-08: no fallback to another date or to the run date.
      - cargo_id or position_id reaches SHIPMENT_ID_ID_CEILING (100,000,
        i.e. 6+ digits) for any row -- confirmed 2026-09-08: guard built
        in from the start rather than left as an unguarded assumption.
      - The resulting shipment_id is not unique WITHIN this batch -- a
        defensive check, catching a same-run collision before it ever
        reaches the database's own UNIQUE constraint. A genuine
        collision AGAINST ALREADY-LOADED data (the Dec 30-31 boundary
        risk ADR 016 documents) is a LOAD-STEP concern, not something
        Phase 1 alone can detect -- see ADR 016's Load-time collision
        detection note. This check only catches the same shipment_id
        appearing twice in one run's own output.

    Returns a counts dict matching every other step's return shape, even
    though this ADDS a column rather than replacing values in an
    existing one.
    """
    year_col = SHIPMENT_ID_YEAR_SOURCE_COLUMN
    cargo_col = SHIPMENT_ID_CARGO_ID_COLUMN
    position_col = SHIPMENT_ID_POSITION_ID_COLUMN

    missing_year_mask = df[year_col].isna()
    if missing_year_mask.any():
        affected_cargo_ids = set(df.loc[missing_year_mask, cargo_col].unique())
        raise ObfuscationValidationError(
            "shipment_id",
            {f"{year_col} (null -- cannot compute shipment_id)": affected_cargo_ids},
        )

    over_ceiling_cargo = df[df[cargo_col] >= SHIPMENT_ID_ID_CEILING]
    over_ceiling_position = df[df[position_col] >= SHIPMENT_ID_ID_CEILING]
    if not over_ceiling_cargo.empty or not over_ceiling_position.empty:
        unmapped: dict[str, set] = {}
        if not over_ceiling_cargo.empty:
            unmapped[f"{cargo_col} (>= {SHIPMENT_ID_ID_CEILING})"] = set(over_ceiling_cargo[cargo_col].unique())
        if not over_ceiling_position.empty:
            unmapped[f"{position_col} (>= {SHIPMENT_ID_ID_CEILING})"] = set(over_ceiling_position[position_col].unique())
        raise ObfuscationValidationError("shipment_id", unmapped)

    overrides = load_conversion_table(
        conv_dir, SHIPMENT_ID_YEAR_OVERRIDE_FILE, SHIPMENT_ID_YEAR_OVERRIDE_KEY_COL, SHIPMENT_ID_YEAR_OVERRIDE_VAL_COL
    )

    cargo_id = df[cargo_col].astype("int64")
    position_id = df[position_col].astype("int64")

    literal_year = df[year_col].dt.year.astype("int64")
    override_year = cargo_id.map(overrides)
    # combine_first: wherever override_year has a real (non-NaN) value,
    # keep it; wherever it's NaN (no override entry for that cargo_id --
    # the normal case, since this table starts empty), fall back to
    # literal_year. This is the override-takes-precedence behavior ADR
    # 016's Collision resolution mechanism describes.
    effective_year = override_year.combine_first(literal_year).astype("int64")

    df[SHIPMENT_ID_COLUMN] = effective_year * 10**10 + cargo_id * 10**5 + position_id

    dupes = df[df.duplicated(subset=[SHIPMENT_ID_COLUMN], keep=False)]
    if not dupes.empty:
        raise ObfuscationValidationError(
            "shipment_id",
            {f"{SHIPMENT_ID_COLUMN} (within-batch collision)": set(dupes[SHIPMENT_ID_COLUMN].unique())},
        )

    return {SHIPMENT_ID_COLUMN: int(df[SHIPMENT_ID_COLUMN].notna().sum())}


# --------------------------------------------------------------------------- #
# Step registry — the runner iterates this list, IN ORDER. Add new steps
# here; run_phase01_ocean_obfuscation.py needs no changes when a step is added.
# ORDER MATTERS for load_port (after vendor), discharge_port (after
# customer), final_destination (after customer), transshipment (after
# BOTH load_port and discharge_port), karsi_pozisyon (after BOTH
# customer and discharge_port), discharge_port_agent (after
# load_port_agent), and mother_carrier (AFTER mbl -- the one step in
# this file with an order dependency running the OPPOSITE direction:
# mbl needs HAT ADI's REAL text as ITS OWN input, so mother_carrier must
# come after, not before). vessel, staff, load_port_agent,
# operations_branch, job_type, mbl, sefer_no, and status have no order
# dependency among THEMSELVES. See each step's docstring above.
# --------------------------------------------------------------------------- #

OBFUSCATION_STEPS = [
    ("vendor", apply_vendor_obfuscation),
    ("customer", apply_customer_obfuscation),
    ("vessel", apply_vessel_obfuscation),
    ("staff", apply_staff_obfuscation),
    ("load_port_agent", apply_load_port_agent_obfuscation),
    ("discharge_port_agent", apply_discharge_port_agent_obfuscation),
    ("operations_branch", apply_operations_branch_obfuscation),
    ("job_type", apply_job_type_obfuscation),
    ("load_port", apply_load_port_obfuscation),
    ("discharge_port", apply_discharge_port_obfuscation),
    ("final_destination", apply_final_destination_obfuscation),
    ("transshipment", apply_transshipment_obfuscation),
    ("karsi_pozisyon", apply_karsi_pozisyon_obfuscation),
    ("mbl", apply_mbl_obfuscation),
    ("sefer_no", apply_sefer_no_obfuscation),
    ("status", apply_status_obfuscation),
    ("mother_carrier", apply_mother_carrier_obfuscation),
    ("container_type", apply_container_type_obfuscation),
]
