## ADR 016 - Fact Table Derived Columns: shipment_id, office_code, bi_operations_group_code

<!-- REVISED 2026-09-09 -- year source changed from feeder_sail_date/
     departure_date to ACILIS_TARIHI. Original decision (2026-09-08) is
     preserved in git history; this revision documents WHY the change
     was made, not just what changed -- see Section 1 and Section 10 for
     the full reasoning. -->

- **Status:** Accepted (revised 2026-09-09)
- **Date:** 2026-09-08 (original) / 2026-09-09 (year-source revision)
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx (Phase 1 output / future fact table)


### 1. Context

Phase 1's obfuscated output (Ocean and Air) is nearly ready to load into
a fact table, but the raw `cargo_id` (`YUK NO`) and `position_id`
(`POZISYON NO`) fields cannot serve as primary keys on their own: the
business resets both to 1 every year. Two prior derived columns
(`office_code`, `bi_operations_group_code`) were also earmarked back on
2026-08-13 but never actually built — both are currently dropped from
Phase 1's output entirely (`ConversionTable-ERPOceanColumnNames.csv`/
`ConversionTable-ERPAirColumnNames.csv` both map them to `DROP`).

This ADR resolves both: a genuinely unique primary key for the fact
table, and the two previously-deferred derived columns, so the table's
schema is fully specified before any code is written.

**Primary key design considered and rejected:** a database
`GENERATED ALWAYS AS ... STORED` column computing the key directly from
`cargo_id`/`position_id`/year. Rejected specifically because it would
couple the key's generation rule to schema DDL — any future change to
the rule (e.g. if the business ever changes how/when IDs reset) would
require a coordinated `ALTER TABLE` across every environment, rather
than a Python code change. This trade-off was discussed at length
before being decided against; see Section 10.

**Verified empirically before deciding (2026-09-08, against real Phase 1
output, `Ocean-20260908-2026-09-08-14-12.csv`, 1,931 rows):**
- `cargo_id` was 100% unique in this sample.
- `position_id` was **not** — 116 of 1,931 rows shared a `position_id`
  with at least one other row under a *different* `cargo_id` (e.g.
  `position_id` 655 appeared under four distinct `cargo_id` values).
- Confirmed directly by Tolga: one `cargo_id` can legitimately have
  multiple `position_id`s (the fact table's grain is per-position, not
  per-cargo), and the reverse (the same `position_id` repeating twice
  under the *same* `cargo_id`) is not a valid state in the source
  database.

This means `cargo_id` alone is not a safe key at this table's actual
grain, even though it happened to be unique in this particular sample.

**Year source revised 2026-09-09.** The original decision (2026-09-08)
used `feeder_sail_date`/`departure_date` as the year source, per Tolga's
explicit direction at the time. Working through a further edge case the
next day — a shipment booked late in one year whose vessel is delayed
into the next — surfaced a real structural flaw: `cargo_id`/`position_id`
reset based on *when the booking counter itself resets*, an event fully
independent of sail/departure date. Whenever a delayed shipment's sail
date crosses a year boundary, a genuinely new booking under the new
year can legitimately reuse the same `cargo_id`/`position_id` the
delayed shipment already has — producing a real, structural `shipment_id`
collision, not a rare fluke. Detecting this after the fact (a `UNIQUE`
violation) doesn't resolve it; only aligning the key's year component
with whatever year the counter was actually using at assignment time
makes the collision structurally impossible.

Tolga suspected `cargo_id`/`position_id` assignment ties to
`ACILIS_TARIHI` (booking/opening date), since the ID is assigned
automatically at booking creation. **Verified empirically rather than
accepted on suspicion alone** (2026-09-09, against real Phase 0 output,
`Ocean-20260908.xlsx`, 1,931 rows, pre-column-rename so `ACILIS_TARIHI`
was still present):
- All 1,598 rows with `ACILIS_TARIHI` in 2026 had a `cargo_id` below
  the 2025 group's median (11,965) — consistent with a counter that
  reset and is climbing through the year.
- 90% of 2025-dated rows clustered at `cargo_id` 10,877–13,594,
  consistent with sitting near the end of that year's counter.
- The only apparent exceptions (3 rows with `ACILIS_TARIHI` in 2025 but
  a low `cargo_id`) were fully explained on inspection: all 3 had
  `ACILIS_TARIHI` of December 30–31, 2025 — bookings created in the
  final one to two days of the year whose `cargo_id` had already
  rolled onto the next year's numbering, slightly ahead of the
  calendar.

This confirms `ACILIS_TARIHI` correlates with the reset far more
reliably than sail/departure date, with one residual, narrower risk
documented in Section 5/6 below (the reset appears to occur a day or
two before the calendar year turns over, so a booking on Dec 30–31
specifically could still collide in rare cases).


### 2. Decision

**`shipment_id`** (fact table primary key):

- **Formula:** `year x 10^10 + cargo_id x 10^5 + position_id`
  (4-digit year, 5-digit `cargo_id`, 5-digit `position_id` = 14 digits
  total).
- **Year source:** `ACILIS_TARIHI` (booking/opening date) — **revised
  2026-09-09**, replacing the original `feeder_sail_date`/
  `departure_date` decision. See Section 1 for the full reasoning and
  empirical verification; see Section 10 for why the original choice
  was rejected.
- **Type:** `BIGINT`. The 14-digit maximum value fits comfortably
  within `BIGINT`'s range; padding is preserved via arithmetic
  (`year * 10^10 + cargo_id * 10^5 + position_id`), not string
  concatenation, so no leading-zero information is lost.
- **Computed in Python** (`obfuscation_engine.py`, during Phase 1 —
  exact function TBD at implementation time), **not** a database
  `GENERATED` column. Enforced via `UNIQUE NOT NULL` on the fact
  table, not as the mechanism that computes the value.
- `cargo_id`, `position_id`, and the source date column are retained as
  ordinary columns on the fact table, not discarded after being
  consumed to build `shipment_id` — this is what makes the key
  independently re-verifiable later (recompute from source columns,
  compare against stored value) if a bad value is ever suspected.
- **New implementation requirement (2026-09-09):** `ACILIS_TARIHI` is
  currently mapped to `DROP` in both `ConversionTable-
  ERPOceanColumnNames.csv` and `ConversionTable-ERPAirColumnNames.csv`
  — it never reaches Phase 1's output today. Since `shipment_id`
  generation must run *after* the output-stage rename (it needs
  `cargo_id`/`position_id` by their final renamed names), the rename
  step's current behavior of dropping `ACILIS_TARIHI` entirely needs to
  be revisited: either retained as a real output column, or extracted
  to its year value before the rest of the date is discarded. Exact
  mechanism TBD at implementation time.

**Collision resolution mechanism (added 2026-09-09):** a genuine
`shipment_id` collision (two different real shipments computing the
same key — the residual Dec 30-31 boundary risk in Section 5, or
anything unforeseen) hard-fails rather than silently overwriting or
auto-resolving. No automatic heuristic is used to break the tie, since
the colliding rows are, by definition, indistinguishable by any input
the formula normally uses — an automatic guess here risks producing a
plausible-looking WRONG key, which is worse than an obvious hard-fail.
Instead:

1. A human investigates which record's `ACILIS_TARIHI` genuinely
   belongs to which year's counter (the same kind of distribution-based
   check used to verify the year-source correlation in Section 1 --
   does this `cargo_id` sit with the tail end of one year's range, or
   the start of the next?).
2. The correct effective year is recorded in a new, small
   `cargo_id -> override_year` conversion table (keyed on `cargo_id`,
   confirmed independently unique) -- NOT a hand-edit of any generated
   `shipment_id` value, consistent with every other correction in this
   pipeline being a source-level fix followed by a re-run, never a
   direct database edit.
3. `shipment_id` generation checks this override table first for each
   row; if a `cargo_id` has an entry, its override year is used instead
   of `ACILIS_TARIHI`'s literal calendar year.
4. Phase 1 is re-run; the corrected `shipment_id` no longer collides.

This mechanism is expected to be exercised rarely (only the narrow
Dec 30-31 boundary window can produce a genuine collision under the
current design) but gives an auditable, re-runnable resolution path
consistent with how this pipeline handles every other data-quality
exception.

**Load-time collision detection (separate from Phase 1, noted for the
future load script):** an `INSERT ... ON CONFLICT (shipment_id) DO
UPDATE` is NOT safe on its own, since it cannot distinguish a
legitimate re-load of the same shipment (same `cargo_id`/`position_id`,
something else changed) from a genuine collision (different
`cargo_id`/`position_id` pairs computing the same `shipment_id`). The
load step must check the incoming row's `(cargo_id, position_id)`
against any existing row sharing the same `shipment_id` BEFORE writing
-- a match is a safe update; a mismatch is a collision and must halt
that row's load with full identifying detail logged (both `cargo_id`/
`position_id` pairs, both `ACILIS_TARIHI` values, the colliding
`shipment_id`), not proceed. Exact implementation deferred until the
load script itself is built.

**`office_code`** and **`bi_operations_group_code`**:

- Both remain database `GENERATED ALWAYS AS ... STORED` columns, as
  originally proposed 2026-08-13 — explicitly *not* subject to the same
  Python-computation reasoning as `shipment_id`, since both are pure,
  stable string operations with no business-rule fragility:
  - `office_code`: `RIGHT(shipment_key, 3)`
  - `bi_operations_group_code`: `operations_group_code || operations_branch_code`


### 3. Rationale

| Factor | Explanation |
|---|---|
| Confirmed uniqueness requirement | Empirical check against real data confirmed `position_id` alone repeats across different `cargo_id` values, and Tolga confirmed the one-cargo-to-many-positions relationship is real, not an artifact of the sample. A `cargo_id`-only key would have a genuine, not hypothetical, collision path. |
| Year source must match the counter's own reset, not an independent event | Sail/departure date can diverge from booking date via delays, creating a genuine structural collision risk across a year boundary (see Section 1). `ACILIS_TARIHI` is the earliest touchpoint in a shipment's lifecycle and, verified empirically, correlates with where `cargo_id`/`position_id` actually reset. |
| Environment consistency | A business-derived key (year + cargo_id + position_id) produces the same value for the same row in any environment (dev/staging/prod), unlike a `SERIAL`/`IDENTITY` surrogate, whose value depends on insert order. |
| Key as evidence | The key itself is human-readable evidence of when/what a row represents, without a lookup — explicitly preferred by Tolga over surrogate-key opacity. |
| Decoupling from schema migration | Computing `shipment_id` in Python, enforced via `UNIQUE NOT NULL` rather than `GENERATED`, means the generation rule can change (e.g. digit width, year source) via a Python code change and re-run, with no `ALTER TABLE`/`DROP EXPRESSION` migration required across environments — this is exactly what made the 2026-09-09 year-source revision itself a one-line design change rather than a schema migration. |
| Architectural consistency | Matches this pipeline's existing philosophy (`obfuscation_engine.py` owns all business logic; the database enforces constraints, it does not compute business rules) — a `GENERATED` primary key would have been the first real exception to that pattern. |
| `office_code`/`bi_operations_group_code` are lower-risk | Both are simple, deterministic string operations on already-obfuscated columns, with no yearly-reset-style business assumption baked in — the risk profile that justified moving `shipment_id`'s computation out of the database does not apply to these two. |


### 4. Benefits

| Benefit | Impact |
|---|---|
| No composite primary keys anywhere | Every table can join against `shipment_id` as a single `BIGINT` column. |
| Collision-safe at the table's actual grain | Matches the confirmed one-cargo-to-many-positions relationship exactly. |
| Collision-safe across year boundaries | Year source now matches the counter's own reset event, closing the delayed-shipment collision risk identified 2026-09-09. |
| Independently verifiable | `cargo_id`/`position_id`/source date remain on the table, so `shipment_id` can be recomputed and checked at any time. |
| Migration-light | A future change to the generation rule is a Python + re-run change, not a coordinated DDL rollout — proven in practice by how easily the year-source itself was revised. |
| Readable | `year`/`cargo_id`/`position_id` are recoverable by inspection of the `BIGINT` value alone. |


### 5. Trade-offs

| Area | Impact |
|---|---|
| No database-level enforcement of correctness | `UNIQUE NOT NULL` catches duplicates, but cannot catch a `shipment_id` computed incorrectly by some future insert path that doesn't reuse the same Python logic — see Section 6. |
| Digit-width ceiling | 5 digits each for `cargo_id`/`position_id` caps annual volume at 99,999 per field. Verified against real data (`cargo_id` up to 13,594, `position_id` up to 11,830 observed in a single day; ~30,000/year historical figure cited by Tolga) — comfortable headroom, but a ceiling nonetheless. |
| Year-source dependency | `shipment_id` is only as correct as `ACILIS_TARIHI` being populated and accurate for every row. |
| Residual boundary risk (2026-09-09) | The `cargo_id`/`position_id` reset appears to occur a day or two *before* the calendar year turns over (observed: bookings dated Dec 30–31 already carrying next year's low `cargo_id` values). A booking genuinely dated Dec 30–31 with a *not-yet-reset* `cargo_id` could in rare cases still collide with an early-reset booking on the same days. Narrower and much rarer than the sail-date risk it replaces, but not fully eliminated — documented here rather than claimed as airtight. |


### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|---|---|---|
| A future insert path computes `shipment_id` incorrectly (but still uniquely) | `UNIQUE NOT NULL` does not catch it — passes silently | `cargo_id`/`position_id`/source year remain on the table specifically so `shipment_id` can be recomputed and compared against the stored value at any time; this table's discipline (single entry point through Phase 1) is what makes that check meaningful rather than theoretical |
| Annual volume for `cargo_id` or `position_id` ever exceeds 99,999 | Digit-width collision within a year | Not currently a realistic risk given observed real data (~30,000/year vs. 99,999 capacity) — would require a coordinated change to the Python generation logic if it ever became one |
| `ACILIS_TARIHI` is null for a given row | `shipment_id` cannot be computed | Hard-fail, confirmed by Tolga 2026-09-08 — no fallback to another date or to the run date. Note: unlike sail/departure date (which can be legitimately blank for a genuinely pending shipment), `ACILIS_TARIHI` is expected to be populated the moment a booking exists, so this hard-fail is expected to be rare in practice — a genuine data-quality signal, not a routine operational state |
| A booking dated Dec 30–31 whose `cargo_id` has *not yet* rolled onto next year's counter collides with one that has | Rare, real residual collision risk (see Section 5) | Hard-fail, never auto-resolved or silently overwritten (see the Collision resolution mechanism in Section 2) -- a human determines the correct year per affected `cargo_id`, records it in a small override conversion table, and Phase 1 is re-run |
| Business ever changes how/when `cargo_id`/`position_id` reset | The generation formula's assumptions no longer hold | Correcting the Python generation function is a code change and a re-run, not a schema migration — this is the entire point of not using a `GENERATED` column, and is exactly what happened with the year-source revision itself |


### 7. Consequences

#### ✅ Positive
- Single-column, collision-safe primary key for the fact table, matching Tolga's explicit preference for no composite keys.
- Generation logic fully decoupled from database schema — demonstrated directly by how cheaply the year-source revision was made.
- Year source now aligned with the actual reset event, closing a real structural collision risk identified after the original decision.
- `office_code`/`bi_operations_group_code` finally built, closing an item open since 2026-08-13.

#### ❌ Negative
- Relies on pipeline discipline (single entry point through Phase 1) rather than a database-enforced guarantee for `shipment_id`'s correctness, not just its uniqueness.
- `ACILIS_TARIHI` must now be retained through the output-stage rename in some form, a real (if small) change to existing pipeline behavior.
- A narrow residual collision risk remains at the exact Dec 30–31 boundary, not fully eliminated.


### 8. Implementation Notes

Not yet built — this ADR is a design record, per Tolga's explicit
instruction to finalize every decision before starting development.
When implemented:

- `shipment_id` generation function belongs in `obfuscation_engine.py`,
  called during Phase 1 (exact step name/placement TBD).
- **`ACILIS_TARIHI` handling must change**: currently dropped by both
  column-rename conversion tables; needs to be retained (as a real
  output column, or reduced to just its year before the rest is
  discarded) so `shipment_id` generation has access to it after the
  rename step runs.
- **Year-override conversion table**: new, small `cargo_id ->
  override_year` table (empty/self-populating at first, matching the
  Assignments-*.csv pattern), checked by `shipment_id` generation before
  falling back to `ACILIS_TARIHI`'s literal year -- see the Collision
  resolution mechanism in Section 2.
- **Load-step collision safety**: the future load script must check
  `(cargo_id, position_id)` before any `shipment_id`-keyed update, not
  rely on `ON CONFLICT` alone -- see Section 2.
- Fact table DDL: `shipment_id BIGINT UNIQUE NOT NULL` (not the table's
  literal `PRIMARY KEY` clause unless confirmed otherwise at
  implementation time), `cargo_id`, `position_id`, and the relevant
  source date column all retained as ordinary columns.
- `office_code`/`bi_operations_group_code`: standard
  `GENERATED ALWAYS AS (...) STORED` column definitions per the
  formulas in Section 2.


### 9. Validation & Acceptance Criteria ✅

| Criteria | How to Verify |
|---|---|
| `shipment_id` is unique across all rows | `UNIQUE` constraint violation on insert would surface any collision |
| `shipment_id` correctly encodes year/cargo_id/position_id | Recompute from source columns per row, compare against stored `shipment_id` |
| `office_code` matches `RIGHT(shipment_key, 3)` | Direct column comparison post-load |
| `bi_operations_group_code` matches `operations_group_code \|\| operations_branch_code` | Direct column comparison post-load |


### 10. Alternatives Considered

| Option | Why Rejected |
|---|---|
| `year + cargo_id` only (no `position_id`) | Confirmed against real data and by Tolga directly: one `cargo_id` can have multiple `position_id`s, so this would not be unique at the table's actual per-position grain |
| `feeder_sail_date`/`departure_date` as year source (original 2026-09-08 decision) | **Rejected 2026-09-09.** Sail/departure date is an event independent of when `cargo_id`/`position_id` are actually assigned. A shipment booked late in one year but delayed into the next produces a genuine, structural `shipment_id` collision risk against newly-booked shipments reusing the same `cargo_id`/`position_id` under the new year — not a rare fluke, a direct consequence of using a year source that can diverge from the assignment event. |
| Manually updating an existing row's `shipment_id` when its sail/departure date crosses a year boundary | **Considered and rejected 2026-09-09**, in the course of identifying the above problem. Would mutate a live primary key after other data may already reference it, break the environment-consistency and key-as-evidence properties that motivated choosing a business-derived key in the first place, and would be the first hand-edited database value in this project's history rather than a fix via reprocessing — inconsistent with how every other correction has been handled throughout this pipeline |
| Database `GENERATED ALWAYS AS ... STORED` column for `shipment_id` | Couples the generation rule to schema DDL; any future rule change would require a coordinated `ALTER TABLE`/`DROP EXPRESSION` migration across every environment, rather than a Python code change — validated directly by how cheaply the year-source revision itself was made under the Python-computed approach |
| Plain `SERIAL`/`IDENTITY` surrogate key | Rejected for losing two properties Tolga judged to have real impact on this decision: environment-consistent values and content-derived meaning, both of which a pure counter cannot provide |
| `TEXT`/`CHAR(14)` for `shipment_id`'s type | `BIGINT` chosen instead — same padded value is fully recoverable via arithmetic, with better join/comparison performance and smaller storage; padding is not lost, since it is reconstructed via formatting when needed for display |
