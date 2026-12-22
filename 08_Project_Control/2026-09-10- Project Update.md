---
title: Project Update
date: 2026-09-10
tags: [shipment-id, adr-016, primary-key, fact-table, milestone, excel-number-format]
aliases: [2026-09-10-project-update]
status: reference
source: conversation (2026-09-10)
related: [[2026-09-08 Project Update]]
---

# Project Update

## Reason

The single most substantial design-through-production day this project
has had: the entire `shipment_id` fact-table primary key strategy was
designed, revised twice based on real edge cases surfaced through
discussion, implemented, and verified working in a real Phase 1 run for
both Ocean and Air — then a genuine display/export bug found by Tolga
in that same real run was diagnosed and fixed the same day.

## The `shipment_id` design deepened significantly beyond ADR 016's
## 2026-09-08 baseline

Picking up from the prior session's "let's discuss more before
implementing" pause, Tolga worked through a sequence of genuinely new
edge cases, each one materially changing the design:

- **PK mutation anti-pattern.** Tolga's own first instinct (assign a
  placeholder year for empty dates, update the PK later when the real
  date arrives) was flagged directly: a live primary key should never be
  rewritten after assignment, since anything referencing it would
  silently go stale. This reframed the "empty date" problem as a
  defer-vs-hard-fail question rather than a mutate-later one.
- **The delayed-vessel scenario.** Tolga raised the real case: a
  shipment booked late in one year whose vessel is delayed into the
  next — should the existing `shipment_id` be manually changed from
  `26xxx` to `27xxx`? Checked **ADR 003** (Type 1 Incremental Model)
  directly rather than guessing, and found it already establishes
  exactly the governing principle ("latest record wins," never a
  hand-edit) — proposed delete-and-reinsert matched on `(cargo_id,
  position_id)` instead of mutating the key.
- **The collision Tolga then identified.** A genuinely sharp catch:
  changing a `shipment_id`'s year component this way could collide with
  a different real shipment that legitimately reuses the same
  `cargo_id`/`position_id` under the new year. Traced the root cause
  precisely: the original year source (sail/departure date) is an event
  fully independent of when `cargo_id`/`position_id` are actually
  assigned, so the two can diverge exactly when a delay happens.
- **`ACILIS_TARIHI` verified empirically, not assumed.** Tolga suspected
  `cargo_id`/`position_id` assignment ties to booking creation. Rather
  than accept the suspicion, checked it directly against real Phase 0
  data (`Ocean-20260908.xlsx`, pulled specifically for this purpose) —
  found strong, near-total correlation (all 1,598 2026-dated rows fell
  below the 2025 group's median `cargo_id`), with one genuine residual
  wrinkle discovered along the way: the counter appears to reset a day
  or two *before* the calendar year turns over (3 bookings dated Dec
  30–31 already carried next year's low `cargo_id` values). **Year
  source changed from `feeder_sail_date`/`departure_date` to
  `ACILIS_TARIHI`.**
- **Collision-handling designed as a two-layer mechanism**, once the
  narrow residual boundary risk was acknowledged rather than dismissed:
  a within-Phase-1 hard-fail (never silently overwritten or
  auto-resolved), plus a separate, explicit note that any future load
  step must check `(cargo_id, position_id)` before an `ON CONFLICT`
  update — a naive `UPSERT` keyed only on `shipment_id` cannot
  distinguish a legitimate re-load from a genuine collision.
- **A new year-override conversion table** designed as the actual
  resolution path for a genuine collision: a human investigates which
  record's `ACILIS_TARIHI` belongs to which year (same
  distribution-based check used to verify the correlation), records the
  correction in a small `cargo_id -> override_year` table, and Phase 1
  is re-run — consistent with this pipeline's standing rule that every
  correction is a source-level fix and a re-run, never a direct
  database edit.

**ADR 016 was revised twice today** to capture all of this — first the
year-source change (with the full empirical verification preserved,
not just the conclusion), then the collision-resolution mechanism
(Section 2 addition, an Edge Cases update, Implementation Notes for the
new override table and the future load-step's collision-safety
requirement).

## Implementation, tested at each stage

- `config.py`: new `SHIPMENT_ID_*` constants (year source now
  `booking_date`, digit ceiling, year-override table). One real MCP
  connector timeout occurred mid-edit; verified via file-modification
  timestamp that nothing had landed before retrying, rather than assume
  either outcome.
- Both column-rename conversion tables (`ConversionTable-
  ERPOceanColumnNames.csv`/`ConversionTable-ERPAirColumnNames.csv`,
  all 4 copies): `ACILIS_TARIHI` changed from `DROP` to `booking_date` —
  a real behavior change, since this field was previously discarded
  entirely.
- New `ConversionTable-ShipmentIdYearOverride.csv` (both copies),
  starting empty.
- `obfuscation_engine.py`: `generate_shipment_id()`, the shared function
  implementing the full formula, both hard-fail policies, the
  override-table lookup, and a within-batch collision check. **A real,
  previously-unnoticed bug caught here**: the first insertion attempt
  reported a successful diff but never actually landed in the file —
  caught only by independently re-verifying the file's content and
  size/timestamp rather than trusting the reported success, then
  correctly re-applied.
- Both Phase 1 runners wired to call `generate_shipment_id()` explicitly
  after their respective output-stage renames.
- Verified with a focused correctness test against real
  `Ocean-20260908.xlsx` data before considering it done: all 1,931 rows
  produced unique `shipment_id` values, zero collisions, values in the
  expected range and format.

## Milestone: real production run, both modes

Tolga ran Phase 0 and Phase 1 for Ocean successfully with the new
`shipment_id` step live — the first real end-to-end proof this design
works outside a sandbox.

## Same-day bug found and fixed: Excel scientific notation on CSV export

Tolga's own real run surfaced a genuine issue: exporting the `.xlsx`
output to CSV showed `shipment_id` values like `2,02601E+13` instead of
the correct 14-digit integer. Diagnosed precisely before proposing a
fix: this is a *display*-format issue in Excel's default "General" cell
format (the underlying `.xlsx` value was almost certainly still exact,
since floats carry more precision than 14 digits need) — but a **real**
data-loss risk specifically on CSV export, since that captures the
displayed string, not the underlying value.

Presented four alternatives (explicit number format, CSV-native output,
text-typed storage, deferring computation to a future load step) with a
clear recommendation. Tolga confirmed the recommended option — explicit
`openpyxl` cell formatting (`number_format = "0"`) applied to
`shipment_id`'s column after each write. Implemented in both runners'
`write_flat_excel()` functions, verified functionally correct via a
sandbox round-trip (write, reload, confirm both the exact integer value
and the plain-integer format survive) before considering it done.

## Open items

- [ ] Full Air Phase 1 re-run with the number-format fix in place — not
      yet confirmed today, only Ocean's run was explicitly reported.
- [ ] Fact table DDL itself — still not started; `shipment_id`'s
      generation is now fully proven, but nothing loads it anywhere yet.
- [ ] Future load-step's `(cargo_id, position_id)` collision-safety
      check — designed and documented in ADR 016, not yet built (no
      load script exists yet).
- [ ] `office_code`/`bi_operations_group_code` `GENERATED` columns —
      still not built, unchanged status since 2026-08-13.
- [ ] `AGENTS.md`/`README.md` staleness — flagged repeatedly, still
      unaddressed.
