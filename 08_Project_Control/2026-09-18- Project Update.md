---
title: Project Update
date: 2026-09-18
tags: [documentation, agents-md, readme, housekeeping]
aliases: [2026-09-18-project-update]
status: reference
source: conversation (2026-09-18)
related: [[2026-09-16 Project Update]]
---

# Project Update

## Reason

A short, focused session closing out an item flagged repeatedly over
the past couple of weeks: `AGENTS.md` and `README.md` had both drifted
badly out of sync with the real, built project.

## `AGENTS.md`/`README.md` fully rewritten

Tolga asked for a reminder of exactly what was stale before deciding to
act — `AGENTS.md` (dated 2026-06-05) still described a directory
structure that no longer exists (`02_Processing/Test/`,
`01_Ingestion/Raw_Excel/`), the pre-rename `core.customers`/
`core.vendors` schema naming, and a three-stage pipeline concept that
predates the actual Phase 0/Phase 1 Python pipeline entirely.
`README.md` had the same schema staleness and described ETL as "next
stage" despite being a fully built, production-run pipeline.

Both rewritten from scratch, grounded in this project's own real
history rather than general assumptions:

- The actual two-phase pipeline (Phase 0 consolidation, Phase 1
  obfuscation) with real script and function names as they exist
  today — `obfuscation_engine.py`'s step registries,
  `generate_shipment_id()`, `apply_container_type_obfuscation()`,
  the two-digit `run_phase00_*`/`run_phase01_*` naming.
- The real current schema state: `raw`/`stg` dropped, `core` active and
  populated, `metadata` kept empty as a possible future capability,
  `fact` planned but not yet built.
- `shipment_id`'s design and the real edge cases that shaped it
  (year-source revision, the collision-resolution mechanism), pointing
  to ADR 016's full revision history rather than just its current state.
- A real, practical gotcha documented for future reference: Tolga's CSV
  exports use Turkish-locale comma decimals, which bit my own
  verification scripts twice (2026-09-09, 2026-09-16) before being
  root-caused — now flagged directly in `AGENTS.md`'s Common Pitfalls
  table so it doesn't happen a third time.
- `08_Project_Control/`'s dated project-update notes pointed to
  explicitly as the most reliable record of what actually happened and
  why, session by session — more trustworthy than any static doc.

Caught and corrected a real one-day date discrepancy in the process:
initially dated the "Last updated" stamp 2026-09-17 (matching the
morning's date check), then verified via a fresh `date` call that a day
had genuinely passed since that check, and corrected to 2026-09-18
before finishing.

## Open items

- [ ] Fact table DDL itself — design fully settled (types, real FKs,
      `container_type`, `office_code`/`bi_operations_group_code`,
      `fact.*` schema, one table per mode), `CREATE TABLE` statements
      not yet written.
- [ ] Load-step collision-safety logic (`(cargo_id, position_id)` check
      before any `shipment_id`-keyed update) — documented in ADR 016,
      still not built, no load script exists yet.
