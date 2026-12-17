## ADR 007 - Layered Data Architecture (RAW → STAGING → CORE → HISTORY → METADATA)

<!-- Numbering corrected 2026-07-19 — internal header previously read "ADR 006",
     out of sync with the filename. Filename is authoritative. -->

<!-- SUPERSEDED 2026-09-16 — the raw.*/stg.* layers this ADR defines were
     never actually adopted by the real pipeline. See the note at the
     top of Section 2 for the full reasoning; original content below is
     preserved for historical record, not edited to pretend this was
     always the plan. -->

- **Status:** Superseded (2026-09-16) — raw.*/stg.* deprecated; core.*/history.*/metadata.* unaffected
- **Date:** 2026-05-22 (original) / 2026-09-16 (superseded)
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx


### 0. Superseded Note (2026-09-16)

This ADR is dated 2026-05-22 — the same day as ADR 009, both citing an
external roadmap document rather than any built implementation
experience. It predates the actual Python-based Phase 0/Phase 1 ETL
pipeline entirely. That pipeline does *all* parsing, canonical mapping,
obfuscation, and validation in Python, outside the database, and writes
one already-clean file per run — there was never a point in the real
workflow where `raw.*`/`stg.*` would have been populated the way this
ADR describes (the ELT-style staged-transformation model these layers
assume).

**Verified empirically, not just assumed, before retiring this ADR**:
queried `raw.shipments` and `stg.shipments` directly on 2026-09-16 —
both hold zero rows. Across this entire project's history, neither has
ever been touched by any real production run.

`core.*` and `history.*` are unaffected — both are genuinely, heavily
used and remain exactly as designed. `metadata.*` (also currently
empty — `data_lineage`, `etl_files`, `etl_runs`, `etl_steps`,
`mapping_registry`, `unmapped_values`) is being kept in place for now
at Tolga's explicit decision, since it could still serve a real,
if not-yet-built, purpose (database-level ETL run tracking,
distinct from the file-based `pipeline_logger.py`/
`pipeline-error-log.csv` logging that already exists) — it is not being
retired alongside `raw.*`/`stg.*` for that reason, and can be dropped
later if that purpose never materializes.

`raw.shipments`/`stg.shipments` (and the `raw`/`stg` schemas
themselves, once confirmed to hold nothing else) are slated for
removal — see the fact-table build session's notes for the actual
`DROP` statements.

Everything below this note is the ORIGINAL 2026-05-22 content,
preserved as-is.


### 1. Context

We require a fully governed, observable, and scalable data architecture.


### 2. Decision

Adopt a schema-based layered architecture:

- raw.*      → ingestion layer (only receives validated data)
- stg.*      → canonical transformation layer
- core.*     → business truth layer (latest state, Type 1)
- history.*  → analytical historical dataset (read-only)
- metadata.* → observability, lineage, mappings

CRITICAL RULE:

No data is allowed into any schema unless it passes the obfuscation and validation gate.

The ingestion flow becomes:

Parse → Canonical Mapping → Obfuscation & Validation → Database Insertion


### 3. Rationale

| Factor | Explanation |
|--------|------------|
| Determinism | explicit layer boundaries |
| Maintainability | no namespace pollution |
| Debuggability | trace per layer |
| Governance | schema-level control |


### 3A. Ingestion Gate Policy (New)

All data must pass a strict validation gate BEFORE entering the database.

- No partial ingestion is allowed
- No "fix later" strategy is allowed
- No database constraints are relied upon for validation

This ensures:
- raw.* contains only valid, usable data
- stg.* does not require defensive cleaning
- core.* remains stable and reliable


### 4. Benefits

| Benefit | Impact |
|--------|--------|
| Clear lifecycle | ingestion → transformation → business → history |
| Observability | metadata tracks everything |
| Safe access control | layer-specific permissions |


### 5. Trade-offs

| Area | Impact |
|------|--------|
| Complexity | requires schema awareness |
| Query verbosity | fully-qualified names |


### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|----------|------|-----------|
| Querying wrong schema | wrong interpretation | strict access control |
| Schema drift | STG breakage | versioned parsers + metadata |


### 7. Consequences

#### ✅ Positive
- Enterprise-grade architecture
- Fully auditable system

#### ❌ Negative
- Slightly higher complexity


### 8. Implementation Notes

#### DB Changes
- Replace `control` with `metadata`
- Add `history` schema
- Enforce fully-qualified naming everywhere
