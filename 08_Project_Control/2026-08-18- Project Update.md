---
title: Project Update
date: 2026-08-18
tags: [phase1-obfuscation, milestone, core-carrier, data-quality]
aliases: [2026-08-18-project-update]
status: reference
source: conversation (2026-08-18)
related: [[2026-08-17 Project Update]]
---

# Project Update

## Reason

The day Phase 1 Ocean obfuscation was finally finished, end to end.
Started with a full referential-integrity audit, which surfaced a real
gap (a missing obfuscation step for `HAT ADI`) via a column-naming
drift check, then closed out the long-deferred output-stage rename.

## Full referential-integrity audit

Checked the real production output file against every relevant
`core.*` table's live reference data, pulled directly from the
database rather than assumed: `shipper`, `consignee`, `staff`,
`carrier`, `branch`, `job_type`, `location`, `cargo_status`, plus the
embedded relationships (`MB/L NO`'s carrier prefix, `KARSI POZISYON
NO`'s region suffix, `YURT DISI GEMI ACENTE`'s exact match to `YURT
ICI GEMI ACENTESI`). Every value in every field resolved cleanly —
the first time all steps' outputs were cross-checked together in one
pass, not just individually.

## `ConversionTable-ERPColumnNames.csv` drift audit

Checked the column-mapping file (source of truth for the eventual
output-stage rename) against everything built so far. Found and fixed,
with Tolga's confirmation at each step:

- `BI_Operation_Group_Code` was mapped to a passthrough rename; should
  be `DROP` — `bi_operations_group_code` is a `GENERATED` column in
  `core.operations_group`, confirmed decided 2026-08-17.
- 6 target names were missing the `_id`/`_code` suffix that the
  already-built role-playing views actually use (`account_manager`→
  `account_manager_id`, `support_manager`→`support_manager_id`,
  `company_to_invoice`→`company_to_invoice_id`, `load_port_agent`→
  `load_port_agent_code`, `job_type`→`job_type_id`, `status_code`→
  `status_code_id`).
  - `YURT DISI GEMI ACENTESI` (source name) was wrong — the real raw
  column is `YURT DISI GEMI ACENTE` (no trailing "SI"), confirmed
  repeatedly against real data all project.
- `operations_branch_code` (not simplified to `branch_code`) confirmed
  as the right choice — matches the established pattern of every
  shared-table field getting a role-specific name (`mother_carrier_
  code`, `load_port_agent_code` both also resolve through
  `core.carrier` but never take its raw column name directly).

## The real find: `HAT ADI` was never actually obfuscated

While auditing, `HAT ADI;mother_carrier_code` stood out — `HAT ADI`
had only ever been used as a *lookup key* (by `mbl`, to derive `MB/L
NO`'s carrier prefix) since the very first obfuscation steps were
built; nothing had ever replaced its own value, and "`HAT ADI` still
real carrier text" had been treated as an expected, correct result in
every prior test. `core.carrier`/`core.mother_carrier_view` existed
specifically for this field and had nothing feeding them.

Built `apply_mother_carrier_obfuscation()` — same mechanism as
`load_port_agent`, but with a genuine reverse-direction order
dependency: it must run **after** `mbl`, not before, since `mbl` reads
`HAT ADI`'s real text as its own lookup key. Caught and fixed a
sandbox-only ordering artifact during testing (confirmed the real
production file was correctly ordered throughout — only my own
incrementally-patched test harness had drifted). Verified precisely:
`mbl` confirmed using real text correctly (0 prefix mismatches against
the real carrier), `HAT ADI` confirmed correctly resolving to
`carrier_code` for every row.

Real production run surfaced 5 rows where `MB/L NO`'s persisted prefix
didn't match the current day's `HAT ADI` — investigated rather than
dismissed, traced to `MB/L NO`'s persisted-assignment mechanism
correctly preserving an older carrier assignment for a real booking
whose carrier was apparently corrected in ERP after the `MB/L NO` was
first assigned. Confirmed acceptable: `MB/L NO`'s trailing digits were
already random, so a "stale" prefix carries no correctness or
re-identification concern.

## Output-stage column rename — the last deferred step, finally built

`apply_output_stage_rename()` built in `obfuscation_engine.py`,
deliberately **not** registered in `OBFUSCATION_STEPS` — every other
step replaces values within existing columns; this restructures the
entire column name/set wholesale, a fundamentally different kind of
operation. Called explicitly by `run_phase1_obfuscation.py` after the
`OBFUSCATION_STEPS` loop completes, with its own logging and a second
row-count integrity check.

`ConversionTable-ERPColumnNames.csv` copied into the working
`02_Processing/obfuscation/` directory for the first time, matching
every other conversion table's dual-copy convention (previously only
existed in `06_Datasets/Company Data/`). Coverage confirmed directly
against a real Phase 0 source file's actual 40 columns, not assumed
from memory.

Hard-fails in both directions, tested explicitly: an unexpected column
present in the data with no entry in the rename table, and an expected
column missing from the data — both raise clearly rather than silently
dropping or leaving something unrenamed.

Real production run: clean, 1822 rows, 41 columns collapsed to 28 (13
correctly dropped). Full referential-integrity audit re-run against
every `core.*` table under the **final canonical column names** —
completely clean.

## Milestone

Phase 1 Ocean obfuscation is now complete, end to end. The real
production output file, as written, is exactly what would be imported
into the eventual fact table — no further pipeline-side transformation
needed. 17 obfuscation steps plus the output-stage rename, all
verified against real production data with full referential integrity
confirmed under final canonical names.

## Open items

- [ ] Fact table — no formal name or schema yet; `office_code` and
      `bi_operations_group_code` are already noted as `GENERATED`
      columns to add once it exists.
- [ ] `customer_contact` — deferred, revisit only if CRM data comes
      into scope.
- [ ] **Air dataset — starting tomorrow.** Ocean's obfuscation
      approach, conversion-table patterns, and hard-fail philosophy
      should transfer directly; `run_phase1_air_obfuscation.py` (not
      yet built) would import the same `obfuscation_engine.py`
      functions per that module's own docstring, since nothing in it
      is Ocean-specific except the runner itself.
