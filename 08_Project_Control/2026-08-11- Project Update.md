---
title: Project Update
date: 2026-08-11
tags: [phase1-obfuscation, data-quality, core-location, transshipment]
aliases: [2026-08-11-project-update]
status: reference
source: conversation (2026-08-11)
related: [[2026-08-10 Project Update]]
---

# Project Update

## Reason

Built cargo status obfuscation end to end — the last remaining
obfuscation target before the pipeline's output-stage rename and
database import can be finalized. What started as a straightforward
dimensional-modeling task (map ERP's status codes to a broader stage
hierarchy for Power BI drill-down) surfaced a real data-quality problem
that needed resolving before anything could be built on top of it.

## Data model: `core.cargo_stage` and `core.cargo_status`

Analyzed `ERP Status Codes.csv` (30 ERP-side status codes) against
`DatabaseTable-CargoStages.csv` (4 broad stages). Confirmed the data was
clean before building anything: `status_code_en` (after trimming
trailing whitespace inconsistencies in the source) collapses cleanly to
26 distinct canonical statuses, each mapping to exactly one stage — no
status ever split across two stages, no truncation collisions in
`erp_status_truncated`.

Two tables created:

- **`core.cargo_stage`** (`stage_id`, `stage_name`) — 4 rows, IDs 1–4
  matching the source file exactly, left ungapped since it's a small,
  stable set unlikely to grow.
- **`core.cargo_status`** (`status_code_id`, `status_code`, `stage_id`)
  — 26 rows. Per Tolga's direction: explicit (not identity-generated)
  primary keys, assigned upfront rather than round-tripped from the
  database after insert, and deliberately **gapped** (100, 110, 120,
  ... 350) to leave room for future insertions without renumbering.
  Column named `status_code` rather than `status_code_en`, since only
  English lives in the database going forward.

Both tables verified independently after commit: row counts, per-stage
breakdown (3/4/10/9), and a real join through the FK all confirmed
correct.

## Critical data-quality finding, then resolved

Cross-checking `erp_status_truncated` (the reference file's truncated
status text) against what actually appears in a real file's `DURUM ADI`
column revealed only **2 of 11 exact matches** — the reference file
did not reliably reflect real production data. Flagged explicitly
before building anything further, rather than silently building a
lookup table known to fail on 82% of real values.

Tolga confirmed the reference file was current and corrected
`erp_status_truncated` directly against real data — across two rounds
of review, resolving all 9 original mismatches plus 2 more found on a
second pass (two status text variants). The obfuscation lookup table
(`ConversionTable-ERPStatusCode.csv`) was rebuilt from the corrected
source each time and re-verified — final result: **11/11 exact matches**
against the same real sample. `status_code_en`/`stage_id` were
unaffected by either correction, so the database tables needed no
changes, only the CSV.

## Filesystem audit

Confirmed `06_Datasets/Company Data/` holds master copies of every
genuine conversion table under `02_Processing/obfuscation/` — the only
files without a master copy are, by design, the auto-generated
`Assignments-*.csv` logs and one retired `.ts` script. Also noted (not
urgent): the master folder holds several older/superseded files never
promoted to the working pipeline directory (`ConversionTable-Customer.csv`,
`ConversionTable-Vendor.csv`, and a few others) — worth a cleanup pass
at some point.

## Pipeline: `apply_status_obfuscation()` built and verified

Same hard-fail, curated-table pattern as `vendor`/`customer`/`vessel` —
not the persisted-assignment pattern, since ERP's status vocabulary is
a small, bounded, slowly-changing set. Registered as the pipeline's
11th step, no order dependency on anything else.

Tested against the specific real file named for verification
(`Ocean-20260810-2026-08-10-15-21.csv`'s leftover, still-real `DURUM ADI`
values, since this step didn't exist when that file was produced): full
sandbox pipeline run, row-level correctness confirmed exactly against
the conversion table, zero mismatches. Then run for real: clean
production run, 0 errors, output independently re-verified the same
way.

**Confirmed hard-fail policy, explicitly**: any future `DURUM ADI` value
not in the conversion table stops the pipeline immediately — no silent
pass-through, no auto-generation, matching every other curated-table
step.

## Real-data validation: shipments by cargo stage

Joined the real production output's `DURUM ADI` (now `status_code_id`)
against `core.cargo_status`/`core.cargo_stage` to compute the actual
distribution requested:

| Stage | Shipments | % |
|---|---|---|
| Booking | 68 | 3.9% |
| Carrier booking confirmation | 7 | 0.4% |
| Port and container operations | 118 | 6.8% |
| Post-sail operations | 1,544 | 88.9% |

Confirms the whole design works end to end — real file, real
obfuscation, real database join, sensible business result (most active
shipments are already at invoicing/closeout, a small tail still in
earlier stages).

## Pipeline state

11 obfuscation steps now registered: `vendor`, `customer`, `vessel`,
`load_port`, `discharge_port`, `final_destination`, `transshipment`,
`karsi_pozisyon`, `mbl`, `sefer_no`, `status`.

## Open items

- [ ] Output-stage column rename in `run_phase1_obfuscation.py` —
      deliberately the last step, built only once obfuscation is fully
      finalized. With `status` now complete, every planned obfuscation
      target is built — this is the one piece standing between
      "finalized" and ready for database import.
- [ ] `load_port_agent`/`discharge_port_agent`/`transshipment_port_agent`
      — source columns confirmed, not yet wired into any obfuscation
      step.
- [ ] Fact table — no formal name or schema yet.
- [ ] `customer_contact` — deferred, revisit only if CRM data comes
      into scope.
- [ ] Minor cleanup: several superseded conversion-table drafts sitting
      in `06_Datasets/Company Data/` with no working-directory
      counterpart, found during today's audit.
