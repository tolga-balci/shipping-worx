## ADR 017 - Legacy Numeric Container Code (container_code)

- **Status:** Accepted
- **Date:** 2026-09-28
- **Revised:** 2026-12-01 (seventh accepted code and split guard, Section 11)
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx (`core.container_type`; future `fact.ocean_fcl_shipments` / `fact.ocean_lcl_shipments`)


### 1. Context

The planned FCL/LCL fact-table split (Phase 2, not yet built — see
ADR 016 for the related `shipment_id` design this split builds on)
needs a composite primary key `(shipment_id, container_code)`, where
`container_code` must be a genuinely numeric type. `container_type`
(the existing ISO 6346 alphanumeric code resolved during Phase 1 — see
`config.py`'s CONTAINER TYPE section) is alphanumeric and cannot serve
that role directly.

No numeric container code existed anywhere in this codebase or
database prior to this decision. Two candidates were considered:

1. Reconstruct the actual pre-1995 ISO 6346 numeric coding system
   (the standard's original, purely-numeric 4-digit predecessor to
   today's alphanumeric codes).
2. Fabricate an internal numeric surrogate ID with no historical basis,
   purely to satisfy the composite key's type requirement.

Neither was acceptable on its own: option 1 could not be verified from
freely available sources (the actual ISO 6346:1984 standard is
paywalled; free sources confirm the *structure* — a purely 4-digit
numeric code — but not a complete, authoritative numeric-to-alphanumeric
equivalence table for all container types), and option 2 would mean
storing a fabricated business value with no real-world meaning, which
this pipeline avoids everywhere else.

This was resolved directly: the real pre-1995 legacy codes were
sourced and finalized, delivered as
`06_Datasets/Source Files/ISO Container Types and Sizes.csv`
(`iso_size_type_code;legacy_iso_size_type_code;...`), superseding both
candidates above.

**Verified before loading (2026-09-28):**
- 82 rows in the CSV — matches `core.container_type`'s existing row
  count exactly.
- All 82 `iso_size_type_code` values are distinct (matches the
  existing primary key).
- Only **64** distinct `legacy_iso_size_type_code` values — the legacy
  code is a many-to-one mapping, not a 1:1 replacement (e.g. `20G0`
  and `20G1` — steel vs. aluminum General Purpose — both legacy-code
  as `2220`; 11 legacy codes are shared this way).

**Checked whether the many-to-one mapping breaks the intended
composite key use** (it does not): `container_type` is a single value
per source row (`KONTEYNER TIPI`, one plain business term per
shipment — confirmed in `config.py`'s CONTAINER TYPE section, only
four real values exist in production: DRY VAN, HIGH CUBE, REEFER,
STANDARD, resolving to only six real ISO codes in practice: `22G0`,
`25G0`, `22R1`, `42G0`, `45G0`, `45R1`). A given shipment's FCL/LCL
split rows are differentiated by size bucket (20ft vs. 40ft), which is
already encoded in the legacy code's own first digit (`22xx` vs.
`42xx`), so the many-to-one collapsing never has to disambiguate two
rows *of the same shipment* — it only means `container_code` alone
cannot distinguish steel from aluminum (etc.) construction, which
`container_type` still carries.


### 2. Decision

`core.container_type` gets a new column:

```sql
container_code NUMERIC(4) NOT NULL
```

populated from `06_Datasets/Source Files/ISO Container Types and
Sizes.csv`'s `legacy_iso_size_type_code` column, keyed on
`container_type_code` (= the CSV's `iso_size_type_code`).

Loaded via truncate-and-reseed (all five columns — the CSV is now the
single authoritative source for the whole table, not just the new
column), rather than an incremental `UPDATE`, to avoid any drift
between old and newly-sourced rows. Executed and verified 2026-09-28
(see Section 9).

`container_code` is **not** a standalone foreign-key target on its
own (not unique — see Section 1). In the future `fact.ocean_fcl_
shipments`/`fact.ocean_lcl_shipments` tables, the real foreign key
relationship stays on `container_type` → `core.container_type
(container_type_code)` (unique); `container_code` rides along as a
non-key numeric attribute, satisfying the composite primary key's
type requirement without being a fabricated value.


### 3. Rationale

| Factor | Explanation |
|---|---|
| Real, sourced data over fabrication | A synthetic surrogate (option 2 in Section 1) would have been an invented business value — inconsistent with this pipeline's standing rule of using real, verifiable codes everywhere else. |
| Verify before load, not after | Row count, distinct-value counts, and the many-to-one structure were all checked against the live `core.container_type` table before any data was written, and the full 82-row set was diffed against the CSV after load — not merely spot-checked. |
| Many-to-one confirmed safe, not assumed safe | The composite-key concern was checked against how the FCL/LCL split will actually use the column (one `container_type`/shipment, size already encoded in the legacy code's first digit), not waved through because it seemed likely to be fine. |
| `container_type` retained alongside `container_code` | Already the design going into this decision (see prior session); this data confirms it was the right call, since `container_code` alone loses real information (construction material) that `container_type` still carries. |


### 4. Benefits

| Benefit | Impact |
|---|---|
| Real numeric key component | `container_code` is an authentic pre-1995 industry code, not a fabricated ID. |
| No information loss | `container_type` remains the disambiguating column where the legacy code collapses distinct modern types. |
| Small, tractable surface | Only 6 of the table's 82 rows are ever actually produced by this pipeline in practice (`22G0`, `25G0`, `22R1`, `42G0`, `45G0`, `45R1`) — the full 82-row reference table exists for completeness/future-proofing, not because this business ships all of them. |


### 5. Trade-offs

| Area | Impact |
|---|---|
| Not independently FK-able | `container_code` cannot be a standalone foreign-key target (not unique); any future table needing to join on it must go through `container_type` instead. |
| Historical accuracy scope | The CSV covers the codes actually relevant to this project's reference table; it is not a claim of covering the entire historical ISO 6346:1965/1984 standard. |


### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|---|---|---|
| A future container_type is added to `core.container_type` without a legacy code | `container_code NOT NULL` would reject the insert | Expected and desired — forces a real legacy code to be sourced before the row is added, rather than defaulting to a fabricated placeholder |
| Something attempts to FK directly to `container_code` | Fails — not unique | By design (see Section 2) — the real relationship is through `container_type` |


### 7. Consequences

#### ✅ Positive
- Composite primary key for the future FCL/LCL fact tables has a genuinely numeric, non-fabricated component.
- Full row-by-row verification (not sampling) confirms the loaded data exactly matches the sourced CSV.

#### ❌ Negative
- None identified beyond the trade-offs in Section 5.


### 8. Implementation Notes

- Schema change: `core.container_type.container_code NUMERIC(4) NOT
  NULL`, applied via truncate-and-reseed, run in pgAdmin Query Tool
  2026-09-28 (this session had read-only `mcp_reader` access and
  could not execute it directly — consistent with this project's
  working agreement).
- `fact.ocean_fcl_shipments`/`fact.ocean_lcl_shipments` DDL: not yet
  finalized — held pending the still-unbuilt FCL/LCL split logic (the
  function that turns one Phase 1 output row into one-or-more
  fact-table rows). That function's design is a separate, open item —
  see project docs draft, not yet promoted to its own ADR.


### 9. Validation & Acceptance Criteria ✅

| Criteria | How to Verify | Result (2026-09-28) |
|---|---|---|
| Row count matches source | `SELECT COUNT(*) FROM core.container_type` = 82 | ✅ 82 |
| No NULL `container_code` | `SELECT COUNT(*) ... WHERE container_code IS NULL` = 0 | ✅ 0 |
| Distinct `container_code` count matches source | `SELECT COUNT(DISTINCT container_code) ...` = 64 | ✅ 64 |
| Distinct `container_type_code` count unchanged | `SELECT COUNT(DISTINCT container_type_code) ...` = 82 | ✅ 82 |
| Every row matches the source CSV exactly | Full row-by-row diff, not a sample | ✅ all 82 rows matched |


### 10. Alternatives Considered

| Option | Why Rejected |
|---|---|
| Reconstruct the actual ISO 6346:1984 numeric standard from free web sources | Could not be verified — the real standard is paywalled; free sources confirm structure only (one worked example), not a complete, authoritative table for all 82 container types. Proceeding would have meant fabricating the missing ~75 entries. |
| Fabricated internal numeric surrogate (e.g. `SERIAL`/`IDENTITY`) | Considered as a fallback when no real source seemed available; superseded once the actual legacy codes were sourced and finalized — no longer needed. |
| Incremental `UPDATE` of the existing `core.container_type` rows instead of truncate-and-reseed | The CSV became authoritative for all five columns, not just the new one; truncate-and-reseed avoids any possibility of drift between rows populated at different times from different sources. |


### 11. Revision 2026-12-01 - Seventh Accepted Code and Split Guard

#### Decision

- The FCL/LCL split accepts `42R1` (`container_code` 4432), the 40 ft
  counterpart of `22R1` under size correction. Its decoy volume range is
  48-52 cubic metres, set by Tolga Balcı.
- `45R1`, the high cube reefer, takes 54-59 cubic metres (previously
  48-52), so that it holds more than `42R1`.
- The 20 ft result of size-correcting `45R1` is `22R1`.
- The split stops on any resolved code it does not accept, for whole and
  part containers alike. Before this change an unaccepted code on a whole
  container produced an empty `container_code`, rejected only at load time.

#### Scope

Phase 1 is unchanged: a 40 ft reefer still resolves to `45R1`, so Phase 1
output does not lead to `42R1`.

#### Volume Ranges in Force

| Code | Cubic metres |
|---|---|
| `22G0` | 25-28 |
| `25G0` | 26-30 |
| `22R1` | 22-24 |
| `42G0` | 54-58 |
| `42R1` | 48-52 |
| `45G0` | 60-65 |
| `45R1` | 54-59 |
