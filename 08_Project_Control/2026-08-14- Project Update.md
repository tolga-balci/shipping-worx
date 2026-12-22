---
title: Project Update
date: 2026-08-14
tags: [phase1-obfuscation, core-carrier, data-quality, vendor-onboarding]
aliases: [2026-08-14-project-update]
status: reference
source: conversation (2026-08-14)
related: [[2026-08-13 Project Update]]
---

# Project Update

## Reason

Closed out yesterday's flagged status-code gap, then built the last
significant obfuscation piece involving real (not decoy) identity
resolution: replacing `YURT ICI GEMI ACENTESI` with real `core.carrier`
codes, shared with `HAT ADI`/`MB/L NO` via one conversion table.

## Yesterday's open item resolved

`DURUM ADI = 'Mailler Softa Eklend'` confirmed to be the same category
as the two existing `Mailler...` statuses (correspondence-logging,
"Booking operations", `cargo_status_id` 240) — Tolga added it directly
to the working conversion table; verified against `core.cargo_status`
and synced to the master copy. Real production run afterward: clean,
1822 rows, 0 errors, `240` confirmed appearing exactly once in the
output.

## `YURT ICI GEMI ACENTESI → core.carrier` — real codes, not decoys

Unlike vendor/customer/vessel/staff, this is **not** identity
concealment — `core.carrier` holds real company names and real SCAC
codes, the same way `HAT ADI`/`MB/L NO` already worked. Checking the 35
distinct real agency values against the existing conversion table found
only 16 exact matches; cross-checking `core.carrier` directly found 3
more (mapped to `APLL`, `HYSL` and `DGIE`; one of the three was a typo variant, and one followed Tolga's Ocean-vs-Air carrier distinction).

13 remained genuinely open. Researched real SCAC codes rather than
guess — confirmed 4 with real-world corroboration (`CGPN`, `VGLT`, `ASIP`, `MEWD`) and flagged two genuine ambiguities rather than guessing; both were resolved directly by Tolga (one is a distinct company, the other confirmed as `WWLL`). Tolga supplied the final 4 real SCAC codes and asked for 9 invented placeholders for the rest, following the established `MTSU`/`QSEU`/`CIRU` pattern (`source='internal_placeholder'`). One correction mid-build: an agency was initially assumed to share a major carrier's code but moved to the placeholder bucket once that assumption was confirmed wrong.

13 new `core.carrier` rows built, committed, and verified (4 real
SCAC / 9 placeholder, correct `is_scac`/`is_canonical`/`source`/
`status_note` on every row). `ConversionTable-ERPCarrierName.csv`
extended from 25 to 44 rows using Tolga's exact source-data spellings
for all 19 new entries (13 new codes + 6 reusing already-existing
codes, including a typo pair both correctly pointing
at `HYSL`).

**Found and fixed a separate, serious drift issue while updating this
file**: the master copy of `ConversionTable-ERPCarrierName.csv` had
been stuck at its original 2026-08-03 state (9 rows) the entire time,
never once updated through all the DHL consolidation and MTSU/QSEU/CIRU
work done since — fully rewritten to match the current 44-row working
copy.

## `apply_load_port_agent_obfuscation()` built and verified

Same hard-fail, curated-table pattern as `vendor`/`customer`/`vessel`,
registered with no order dependency, right after `staff`. Deliberately
scoped to only `YURT ICI GEMI ACENTESI` — `YURT DISI GEMI ACENTESI`
(`discharge_port_agent`) is not wired up and its coverage against
`core.carrier` hasn't been checked.

Verified thoroughly before and after real use: full sandbox pipeline
run (no regressions across all 13 steps), all 35 originally-failing
real values confirmed resolving against the updated table, row-level
correctness confirmed exactly, and `HAT ADI` confirmed unaffected by
sharing the same conversion table as a different column. Real
production run afterward: clean, 1822 rows, 0 errors, all 33 distinct
output codes independently confirmed valid, including every code added
today.

## Role-playing views for `core.carrier`

Same pattern as `core.shipper`/`core.staff` — one physical table
serving two roles (`HAT ADI`'s carrier identity and `YURT ICI GEMI
ACENTESI`'s agency identity) needs two views, not one shared reference,
for clean BI relationships. `core.mother_carrier_view` (reusing
`history.shipments_archive`'s established `mother_carrier_code`/
`mother_carrier_name` terminology) and `core.load_port_agent_view`,
both built, committed, and verified — 69 rows each, correctly aliased,
`mcp_reader` access confirmed automatic via the existing default-privilege
rule.

## Pipeline state

13 obfuscation steps now registered: `vendor`, `customer`, `vessel`,
`staff`, `load_port_agent`, `load_port`, `discharge_port`,
`final_destination`, `transshipment`, `karsi_pozisyon`, `mbl`,
`sefer_no`, `status`.

## Open items

- [ ] `YURT DISI GEMI ACENTESI → discharge_port_agent` — not yet
      checked against `core.carrier` or wired into any obfuscation
      step.
- [ ] `transshipment_port_agent` — still has no source column at all.
- [ ] Output-stage column rename in `run_phase1_obfuscation.py` —
      still the deliberate last step before database import.
- [ ] Fact table — no formal name or schema yet.
- [ ] `customer_contact` — deferred, revisit only if CRM data comes
      into scope.
- [ ] Minor cleanup: other superseded conversion-table drafts in
      `06_Datasets/Company Data/` with no working-directory counterpart
      (noted 2026-08-11) — today's `ConversionTable-ERPCarrierName.csv`
      drift turned out to be a live, active file, not just a draft, so
      this class of issue may be broader than first thought.
