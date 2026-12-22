---
title: Project Update
date: 2026-09-16
tags: [fact-table, ddl, raw-stg-deprecated, container-type, adr-007, adr-009, milestone]
aliases: [2026-09-16-project-update]
status: reference
source: conversation (2026-09-16)
related: [[2026-09-10 Project Update]]
---

# Project Update

## Reason

A genuinely dense day spanning three separate strands of work: verifying
the Excel-scientific-notation fix in real production data, deprecating
two foundational-but-never-implemented ADRs after an empirical
investigation, and the full lifecycle of a new `container_type`
mechanism — from "is this over-engineering?" through a real business
rule, a real bug found in production, and a final measurement mystery
resolved.

## Air CSV export fix confirmed in production

Independently verified `Air-20260916-2026-09-16-11-38.csv`: `shipment_id`
reads as clean `int64`, no scientific notation, all 28 rows unique with
zero mismatches recomputing from source columns, and full referential
integrity across every FK. Closes out the number-format fix from
2026-09-10 with real proof, not just a sandbox test.

## `raw`/`stg` schemas deprecated, `metadata` kept

Tolga's own observation — this project is ETL, not ELT, so does the
`raw`/`stg` database layering from ADR 007 still serve a purpose? —
led to a real investigation rather than a quick answer. Both ADR 007
and ADR 009 turned out to be dated the same day (2026-05-22), both
citing an inaccessible external roadmap, both far more abstract than
any ADR written after real implementation experience. Confirmed
empirically before concluding anything: `raw.shipments`, `stg.shipments`,
and all 6 `metadata.*` tables hold zero rows — never touched by any real
production run in this project's history.

`raw`/`stg` dropped; `metadata` kept at Tolga's explicit decision, since
it could still serve a real, if not-yet-built, purpose (database-level
ETL run tracking) distinct from the existing file-based logging. Both
ADRs updated in place — ADR 007 formally marked Superseded with the
full empirical reasoning preserved, ADR 009 given a lighter, scoped note
since its own actual claim (folder-level architecture) still holds. Hit
the same "transaction not yet committed" pattern as before when
verifying the `DROP SCHEMA` — caught via independent verification,
confirmed clean once actually committed.

## Fact table groundwork: types, FKs, schema naming

Confirmed column types (`booking_date` DATE, `shipment_key` TEXT,
container counts NUMERIC) and a real architectural decision: unlike
`shipment_id` (deliberately kept out of the database to decouple the
generation rule from schema DDL), FK constraints on the fact table
*will* be real, enforced database constraints — Tolga's reasoning being
that relying on Python's validation alone would be a single point of
failure, and referential integrity is a permanent structural guarantee,
not a business rule that might change. `office_code`/
`bi_operations_group_code` confirmed for inclusion as `GENERATED`
columns. One-table-per-transport-mode confirmed (Ocean/Air/Ground).
Schema naming researched (Kimball-style `fact`/`dim` schemas vs. the
dbt-era prefix-within-one-schema convention) — recommended `fact.*` as
the better fit specifically *for this project*, matching its own
established schema-by-role pattern (`core`, `history`, `metadata`), not
because it's more broadly "standard." Confirmed.

## `container_type`: full lifecycle in one day

Drafting the actual fact table DDL surfaced a real gap: `container_type`
had no dedicated reference table. Checked both a public GitHub ISO
Container Codes dataset and Wikipedia's ISO 6346 article before
concluding the full standard (hundreds of codes across many historical
revisions, three genuinely separate dimensions with real engineering
detail) would be genuine over-engineering — confirmed by checking real
data, which uses only 4 plain business terms (`HIGH CUBE`, `DRY VAN`,
`REEFER`, `STANDARD`), not ISO codes at all.

Tolga then specified the actual business logic in detail: a
non-hard-fail warning for a positive container count with no type
(surfaced in both Phase 0 and Phase 1 output); LCL fractional counts
(e.g. `0.25`) rounding up for classification only, never mutating the
stored value; and an explicit 8-rule mapping (4 business terms × 2 size
buckets → 6 real ISO codes, grounded in `06_Datasets/Source Files/ISO
Container Types and Sizes.csv`, a small curated reference matching
Wikipedia's own "most common codes" table). Built: `config.py`'s full
`CONTAINER_TYPE` section, the 8-row conversion table,
`apply_container_type_obfuscation()` (new composite-key step,
registered in `OBFUSCATION_STEPS`), and `check_container_type_warnings()`
duplicated in both Ocean runners per the established
`write_flat_excel()`-style per-runner duplication precedent. `numpy`
added as a new dependency (`np.ceil` for the rounding rule).

Comprehensive coverage revisited later the same day: rather than the
initial 6-code table, Tolga asked to ingest the *entire* curated
reference file — not a reversal of the over-engineering call, since it's
the same small (~82-row) file, just ingested in full rather than
hand-picked. Built with all 4 source columns (code, description, group
code, group description) for genuine reference value, not just more
codes.

## A real production bug found, root-caused, and fixed

A real Phase 1 run surfaced 17 rows where `container_type` held raw
business text (`HIGH CUBE`/`DRY VAN`) rather than a resolved ISO code
— working exactly as originally designed (no container count meant no
size bucket, so the row was correctly left untouched), but revealing a
real downstream consequence nobody had specified: raw text there would
break the `core.container_type` FK constraint at load time. Verified to
10 decimal places that these were genuinely, exactly zero counts, not a
display artifact.

Tolga checked with the business and confirmed this is a real, legitimate
operational case (the count was simply never recorded), not a data
quality gap — with a concrete resolution rule: `HIGH CUBE`/`REEFER` →
impute `40_ft_container = 1`; `DRY VAN`/`STANDARD` → impute
`20_ft_container = 1`. Confirmed this is a genuine, permanent mutation
of the stored count value (not just an internal classification aid, the
way the LCL rounding rule works), and that the now-resolved warning
should be removed entirely rather than softened — "don't flag if not an
issue." Implemented and verified against the real 17-row case before
declaring done: zero rows left holding raw text, zero unmapped values.

## Verified in real production, and a long-standing mystery finally resolved

A fresh Phase 0/Phase 1 run confirmed the imputation fix working
correctly in production (`45G0` +16, `22G0` +1, matching the confirmed
counts exactly) across all four output files (Phase 0/Phase 1, Ocean/
Air), with full referential integrity re-confirmed throughout.

Along the way, finally root-caused the "Phase 0 reports a different
count than the actual file shows" puzzle that had been flagged as open
since 2026-09-09: it was never a pipeline bug at all — Tolga's CSV
exports use Turkish-locale comma-decimal formatting (e.g. `"0,33"`),
which my own ad-hoc verification scripts were silently mis-parsing as
`NaN` → `0`, making genuinely-fractional LCL rows look like false
zero-count matches. Confirmed by re-parsing with the correct decimal
separator: the true count matched Phase 1's actual output exactly. The
production pipeline itself was never affected, since `data_aggregator.py`
already handles this conversion internally — purely an artifact of how
*I* was reading Tolga's CSV re-exports for verification.

## Open items

- [ ] Fact table DDL itself — types, FKs, and `container_type` are all
      now settled; the actual `CREATE TABLE` statements for
      `fact.ocean_shipments`/`fact.air_shipments` haven't been written
      yet.
- [ ] Load-step collision-safety logic (`(cargo_id, position_id)` check
      before any `shipment_id`-keyed update) — documented in ADR 016,
      still not built, no load script exists yet.
- [ ] `office_code`/`bi_operations_group_code` `GENERATED` columns —
      confirmed for inclusion, not yet built as part of the fact table
      DDL.
- [ ] `AGENTS.md`/`README.md` staleness — flagged repeatedly, still
      untouched.
