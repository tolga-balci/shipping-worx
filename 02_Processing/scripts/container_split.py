"""
File: container_split.py
Layer: 02_Processing / Load-step helper (future Phase 2)
Responsibility: splits one Phase 1 ocean-output row into the fact-table
                rows it produces for fact.ocean_fcl_shipments (whole
                containers) / fact.ocean_lcl_shipments (fractional
                shares, and no-visibility rows) -- see the project's
                "fact.ocean_fcl_shipments / fact.ocean_lcl_shipments --
                Design Draft" doc and ADR 017.

NOW WIRED INTO run_phase02_ocean_fcl_lcl_split.py. Still standalone and
independently testable without a live database, matching
shipment_load_helpers.py's existing pattern in this codebase. See
test_container_split.py.

DELIBERATELY A PURE, DB-FREE TRANSFORM: this module never queries
core.container_type itself. container_code (the numeric legacy code --
see ADR 017) is resolved by the CALLER from container_type -- keeping
this module testable with plain Python values, no database connection
required.
"""

import hashlib
import random
from dataclasses import dataclass
from typing import Optional


# ---------------------------------------------------------------------------
# CONTAINER CBM RANGES -- practical loading capacity (NOT theoretical
# nominal capacity) for the 7 container_type ISO codes this split accepts.
# Six come out of Phase 1 (confirmed 2026-09-16 -- see config.py's
# CONTAINER TYPE section: KONTEYNER TIPI only ever holds one of 4 real
# business terms, resolving to 6 ISO codes, out of the 82 rows in the full
# core.container_type reference table). The seventh, 42R1, is the 40ft
# counterpart of 22R1 under size correction (added 2026-12-01).
#
# See the project's design-draft doc, Section 4, for the original sourcing
# and derivation notes.
#
# Confirmed by Tolga (2026-12-01): two sets of ranges existed (the ones
# first stated and the researched ones first coded here). For each type the
# set whose range STARTS LOWER applies, both ends taken from that set:
# 25G0, 42G0 and 45G0 changed; 22G0 and 22R1 stayed.
# The two 40ft reefers follow a later decision the same day: the high cube
# 45R1 holds more than the standard-height 42R1.
# ---------------------------------------------------------------------------
CONTAINER_CBM_RANGES: dict[str, tuple[float, float]] = {
    "22G0": (25.0, 28.0),   # 20ft General Purpose
    "25G0": (26.0, 30.0),   # 20ft GP High Cube
    "22R1": (22.0, 24.0),   # 20ft Reefer
    "42G0": (54.0, 58.0),   # 40ft General Purpose
    "42R1": (48.0, 52.0),   # 40ft Reefer -- added 2026-12-01, range set by Tolga
    "45G0": (60.0, 65.0),   # 40ft GP High Cube
    "45R1": (54.0, 59.0),   # 40ft Reefer High Cube
}

# Size correction (see _size_correct()) only swaps the leading digit. Where
# that produces a code this pipeline does not use, the code to use instead
# is listed here. Confirmed by Tolga (2026-12-01): a 20ft reefer is 22R1
# (swapping the digit of the 40ft reefer 45R1 would give 25R1).
SIZE_CORRECTION_OVERRIDES: dict[str, str] = {
    "25R1": "22R1",
}


class UnknownContainerTypeError(ValueError):
    """
    Raised when a row's container_type is not one of the known codes
    this split accepts (see CONTAINER_CBM_RANGES above).

    Hard-fail, matching this pipeline's standing policy for every
    other static-table step (config.py's apply_container_type_
    obfuscation() hard-fails the same way on an unmapped KONTEYNER
    TIPI value) -- a genuinely new container type appearing in
    production data is a real signal that CONTAINER_CBM_RANGES (and
    the fact-table design itself) needs to be revisited, not silently
    absorbed with a guessed range.
    """


@dataclass
class SplitRow:
    """
    One output row from split_fcl_lcl() -- either an FCL row (a whole
    container, destined for fact.ocean_fcl_shipments) or an LCL row (a
    fractional container share, or a no-visibility row, destined for
    fact.ocean_lcl_shipments).

    Deliberately narrow: only the columns THIS function decides.
    Every other fact-table column (cargo_id, job_type_id, carrier
    codes, dates, ...) is copied by the caller from the source row
    unchanged -- this function's only job is deciding how many output
    rows exist and what their container-specific values are.

    is_lcl            -- which fact table this row belongs to.
    size_column        -- "20_ft_container" or "40_ft_container": which
                          of the two Phase 1 source count columns this
                          row's `count` came from. The CALLER uses this
                          only to pick which source amount to carry --
                          it is NOT persisted as its own fact-table
                          column. Size is derivable from container_type
                          (its first digit -- "2" = 20ft, "4" = 40ft,
                          confirmed in ADR 017), so the fact tables get
                          a GENERATED STORED column instead (matching
                          ADR 016's existing office_code/
                          bi_operations_group_code pattern) rather than
                          this project storing the same fact twice.
                          None for a no-visibility row -- there is no
                          real size to report, and previously hardcoding
                          "20_ft_container" here was a bug: it implied a
                          size that was never actually known. Setting
                          ONLY this column's `count` and leaving the
                          other at its table default (0) is what
                          prevents the row-contamination bug an earlier
                          draft of this function had (copying the whole
                          source row into each branch leaked the OTHER
                          size's raw, unprocessed value into a row that
                          should only ever represent one size).
    count               -- whole number (FCL) or fraction (LCL, e.g. 0.34).
    container_type      -- the resolved ISO 6346 code, e.g. "22G0",
                          SIZE-CORRECTED for this row's own bucket (see
                          _size_correct() below) -- never simply the
                          source row's raw container_type value when
                          that value's leading digit doesn't match this
                          bucket's own size. None only for a
                          no-visibility LCL row.
    container_code      -- always None here; resolved by the caller
                          from container_type via core.container_type
                          (see ADR 017) -- this module never touches
                          the database.
    shipment_volume     -- decoy CBM, LCL rows only. None for every FCL
                          row and for the no-visibility row (there is
                          no container to estimate a volume for).
    """
    is_lcl: bool
    size_column: Optional[str]
    count: float
    container_type: Optional[str]
    container_code: Optional[int]
    shipment_volume: Optional[float]


def _size_correct(container_type: str, size_digit: str) -> str:
    """
    Forces container_type's leading (size) digit to match the bucket
    it is being used for -- '2' for the 20ft bucket, '4' for the 40ft
    bucket -- per Tolga's confirmed business rule (2026-09-29):

    The source ERP carries only ONE container_type field per row, even
    on a row where BOTH the 20ft and 40ft count columns are populated
    (a shipment can genuinely have containers of both physical sizes).
    That single field is only ever reliable for whichever bucket it
    actually describes -- the other bucket's containers are real, but
    their true type was never captured, only their size (which bucket
    they're counted in). "Always use 2 for twenty_ft, 4 for forty_ft
    when you need to assign a number/shape/size" is the resolution:
    trust the bucket's own size over the shared field's leading digit,
    always, not just when the two disagree.

    This was found via a real PK collision in fact.ocean_fcl_shipments
    (whose key is (shipment_id, container_code)): a row with
    twenty_ft_container=1, forty_ft_container=2, container_type="42G0"
    previously produced TWO rows -- one per bucket -- that both
    resolved to container_code 4220, because both used the same raw
    "42G0" regardless of which bucket the count came from. Applying
    this correction gives the 20ft bucket "22G0" instead, which
    resolves to a genuinely different container_code -- no more
    collision, and (more importantly) a 20ft container no longer
    silently reports a 40ft-shaped code even in the ordinary
    single-bucket case where nothing collides to reveal the mistake.

    Only the leading digit changes -- the rest of the code (which
    encodes the equipment class: General Purpose vs Reefer, standard
    vs High Cube) is preserved as-is, except for the confirmed cases in
    SIZE_CORRECTION_OVERRIDES. A result with no entry in
    CONTAINER_CBM_RANGES makes split_fcl_lcl() raise
    UnknownContainerTypeError -- hard-fail, not a silent guess, matching
    this pipeline's standing policy.
    """
    corrected = size_digit + container_type[1:]
    return SIZE_CORRECTION_OVERRIDES.get(corrected, corrected)


def _lcl_seed(shipment_id: int, container_type: str) -> int:
    """
    Deterministic seed for this row's decoy shipment_volume, so
    re-running Phase 2 on the same input reproduces the IDENTICAL
    decoy value every time -- this pipeline's standing rule that a
    re-run must be reproducible, not just re-executable (see the
    working agreement's "Fail fast, fix at source, re-run").

    Built only from shipment_id + container_type -- both are already
    stable and deterministic for a given row by the time this function
    runs (shipment_id per ADR 016; container_type already resolved --
    and, since 2026-09-29, size-corrected -- by the time it reaches
    here). Deliberately NOT built from wall-clock time or
    row-processing order, either of which would make the decoy value
    different on every re-run -- exactly what "deterministic" here is
    ruling out.
    """
    key = f"{shipment_id}:{container_type}".encode("utf-8")
    # A full sha256 hex digest is a 256-bit integer -- far bigger than
    # random.Random() needs as a seed. Reducing it to 32 bits keeps the
    # seed a plain, ordinary int without weakening the determinism
    # property this function exists for (same key -> same seed, always).
    return int(hashlib.sha256(key).hexdigest(), 16) % (2**32)


def _decoy_cbm(shipment_id: int, container_type: str, fraction: float) -> float:
    """
    Decoy shipment_volume for one LCL row: a plausible CBM figure,
    drawn from CONTAINER_CBM_RANGES's practical-loading range for
    container_type, scaled by this row's fractional container share.

    Deterministic per (shipment_id, container_type) via _lcl_seed() --
    calling this twice with the same three arguments always returns
    the same value.

    Raises UnknownContainerTypeError if container_type has no entry in
    CONTAINER_CBM_RANGES.
    """
    if container_type not in CONTAINER_CBM_RANGES:
        raise UnknownContainerTypeError(
            f"container_type {container_type!r} has no CBM range defined -- "
            f"known types: {sorted(CONTAINER_CBM_RANGES)}"
        )
    low, high = CONTAINER_CBM_RANGES[container_type]
    rng = random.Random(_lcl_seed(shipment_id, container_type))
    return round(fraction * rng.uniform(low, high), 3)


def split_fcl_lcl(
    shipment_id: int,
    container_type: Optional[str],
    twenty_ft_count: float,
    forty_ft_count: float,
) -> list[SplitRow]:
    """
    Splits one Phase 1 ocean-output row into the fact-table rows it
    produces: zero-or-more FCL rows (whole containers) and zero-or-one
    LCL row (a fractional container share, or a no-visibility row).

    THREE CASES:

    1. NO-VISIBILITY (container_type is None): both counts are
       genuinely 0 and no container detail was ever recorded for this
       shipment -- a real, legitimate business case, not a
       data-quality gap (see config.py's CONTAINER TYPE section: "A
       null KONTEYNER TIPI on a row with both counts at 0 is left
       completely untouched"). Produces exactly one LCL row with
       container_type/container_code/shipment_volume all None -- this
       is the row fact.ocean_lcl_shipments' surrogate-key design
       exists to accommodate (container_code can't be part of a plain
       composite PRIMARY KEY when it's sometimes NULL).

       Note: this function is never reached with container_type=None
       AND a populated count, or vice-versa in an unresolved state --
       Phase 0 already drops rows with both counts at 0 AND no
       container_type/TEU at all (data_aggregator.py's
       _apply_business_filters() Rule 5), and Phase 1's own zero-count
       TEU-derived imputation (config.py, CONTAINER TYPE section)
       already fills in a real count for any row where container_type
       IS populated but counts were both 0. So by the time a row
       reaches this function, container_type=None reliably means the
       genuine no-visibility case, nothing else.

    2. WHOLE CONTAINERS (a count's integer part >= 1): one FCL row per
       size bucket with a non-zero whole part. A single input row CAN
       produce FCL rows for BOTH sizes (e.g. twenty_ft=2, forty_ft=1 --
       two distinct FCL rows, one per size, never collapsed into one).

    3. FRACTIONAL SHARE (a count's part below 1.0, e.g. 0.34): one LCL
       row per size bucket with a non-zero fractional part, carrying a
       deterministic decoy shipment_volume (see _decoy_cbm()).

    A single input row can land in MORE THAN ONE case at once -- e.g.
    twenty_ft_count=1.34 produces one FCL row (the whole 20ft
    container) AND one LCL row (the 0.34 fractional share). Each
    output SplitRow carries only ITS OWN size_column/count -- see
    SplitRow's docstring for why that, not a copy-then-zero step, is
    what keeps the two sizes from contaminating each other.

    SIZE-CORRECTED container_type per bucket (2026-09-29, see
    _size_correct()'s docstring for the full story): the source row's
    single container_type value is only trustworthy for whichever
    bucket it actually describes. Every output row's container_type is
    corrected to match ITS OWN bucket's size digit before use -- this
    is what keeps a shipment with both twenty_ft_count and
    forty_ft_count populated from producing two rows that collide on
    the same container_code, and what stops a single-bucket row from
    silently carrying the wrong size's code when the source field's
    digit doesn't match its own bucket either.

    Raises UnknownContainerTypeError, for FCL and LCL rows alike, if a
    bucket's size-corrected container_type has no entry in
    CONTAINER_CBM_RANGES.
    """
    if container_type is None:
        return [
            SplitRow(
                is_lcl=True,
                size_column=None,   # no real size to report -- see SplitRow's docstring
                count=0.0,
                container_type=None,
                container_code=None,
                shipment_volume=None,
            )
        ]

    rows: list[SplitRow] = []

    for size_column, raw_count, size_digit in (
        ("20_ft_container", twenty_ft_count, "2"),
        ("40_ft_container", forty_ft_count, "4"),
    ):
        whole = int(raw_count)                     # floor -- the whole-container part
        fraction = round(raw_count - whole, 3)      # the LCL remainder, if any
        bucket_type = _size_correct(container_type, size_digit)

        # Guard: every row about to be written -- FCL as well as LCL --
        # must carry a code this pipeline knows. Without it an unknown
        # code on a whole container left the split with an empty
        # container_code and failed only later, at the database.
        if (whole >= 1 or fraction > 0) and bucket_type not in CONTAINER_CBM_RANGES:
            raise UnknownContainerTypeError(
                f"container_type {container_type!r} resolves to {bucket_type!r} "
                f"for the {size_column} count, which is not a known code -- "
                f"known types: {sorted(CONTAINER_CBM_RANGES)}"
            )

        if whole >= 1:
            rows.append(
                SplitRow(
                    is_lcl=False,
                    size_column=size_column,
                    count=float(whole),
                    container_type=bucket_type,
                    container_code=None,       # resolved by the caller, see ADR 017
                    shipment_volume=None,      # FCL rows never carry a decoy volume
                )
            )

        if fraction > 0:
            rows.append(
                SplitRow(
                    is_lcl=True,
                    size_column=size_column,
                    count=fraction,
                    container_type=bucket_type,
                    container_code=None,       # resolved by the caller, see ADR 017
                    shipment_volume=_decoy_cbm(shipment_id, bucket_type, fraction),
                )
            )

    return rows
