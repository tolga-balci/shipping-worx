---
title: Project Update
date: 2026-09-03
tags: [air-obfuscation, milestone, core-airport, core-cargo-status, data-quality]
aliases: [2026-09-03-project-update]
status: reference
source: conversation (2026-09-03)
related: [[2026-08-21 Project Update]]
---

# Project Update

## Reason

First session in roughly two weeks. Closed out every remaining Air
Phase 1 design question, built the load/discharge airport data,
finalized the Air-specific output-stage rename, and then built and
tested the full Air Phase 1 pipeline end to end — a genuine milestone,
mirroring Ocean's own completion.

## Load/discharge airport data for vendors and consignees

Confirmed logic: unlike the earlier (rejected) idea of matching real
observed shipping patterns, airport assignments are based on each
decoy vendor/consignee's own DECOY location, since this is not the
production project. Researched the nearest airport to each of 8
vendor and 5 consignee decoy locations, preferring genuine cargo
capacity over pure geographic proximity where they diverged — caught
and corrected one such case before it was built: Bodrum's own airport
(BJV) was rejected in favor of İzmir Adnan Menderes after research
confirmed BJV is tourist/passenger-only with no meaningful cargo
operations. Enschede's real-but-minor regional airport (Twente) was
similarly set aside in favor of Amsterdam Schiphol, at Tolga's
direction.

`core.vendor_load_airport` (8 rows) and `core.customer_discharge_airport`
(5 rows) built and verified, along with matching
`ConversionTable-VendorLoadAirport.csv`/`ConversionTable-
CustomerDischargeAirport.csv` (both copies). One real transcription
mistake caught and fixed before presenting the transaction: a
copy-paste error had assigned Bodrum's row the wrong airport.

## Air output-stage column rename reviewed — one real mistake caught, one retracted

Reviewed Tolga's `ConversionTable-ERPAirColumnNames.csv` against
everything established for Air. Found what looked like a swapped
target between `KARSI POZISYON NO` and `KARSI YUK NO`; Tolga pushed
back, citing a genuine schema difference between Ocean and Air.
Verified directly against real raw Air data before accepting either
position — confirmed Tolga was right and the original flag was wrong:
in every real row, `KARSI POZISYON NO` is empty and `KARSI YUK NO`
holds the actual shipment-key-pattern value, the reverse of Ocean's
column-to-field mapping. Retracted the incorrect flag rather than
insist on it.

## Air Phase 1 pipeline — built and tested end to end

Confirmed final design decisions before writing any code: `HAVAYOLU`
is not obfuscated at all (stays real text — no reason to, and `MAWB
NO` carries no carrier-derived information the way `MB/L NO` does);
`MAWB NO` is randomize-only with persisted cross-run assignment, no
carrier lookup; `YURT DISI ACENTE` is an unconditional copy of
`HAVAYOLU`'s value; `CIKIS LIMANI`/`VARIS LIMANI` depend on the
resolved vendor/consignee respectively, matching Ocean's own
dependency shape but via the new airport-specific conversion tables;
`KARSI POZISYON NO`'s mechanism (on `KARSI YUK NO`) is identical to
Ocean's.

Built `config.py`/`obfuscation_engine.py` additions (5 new functions:
`mawb`, `yurt_disi_acente`, `air_load_port`, `air_discharge_port`,
`air_karsi_pozisyon`, plus `apply_air_output_stage_rename()`), the
`AIR_OBFUSCATION_STEPS` registry, and `run_phase1_air_obfuscation.py`.
Deliberately wrote Air-specific variants rather than parameterizing or
modifying the proven, working Ocean functions (`apply_karsi_pozisyon_
obfuscation()`, `apply_output_stage_rename()`) wherever the target
column or file genuinely differs, to avoid any risk of regression in
Ocean's pipeline. Six Ocean steps reused directly where the raw column
name and mechanism are identical (vendor, customer, staff,
operations_branch, job_type, status) or close enough to share safely
(sefer_no).

Built a full sandbox environment and tested against the real
`Air-20260818.xlsx` file before considering any of this done. Three
real, previously-undetected issues surfaced only by actually running
the code against real data, not by reviewing files:

- Two of the four Air status text values didn't exactly match the raw
  data's capitalization/spelling (a fifth, entirely new status was also discovered this way) — corrected in the
  conversion table.
- **`ConversionTable-ERPAirColumnNames.csv` was missing its header row
  entirely**, in both the working and master copies — this would have
  broken the pipeline in production. Caught only by running the actual
  rename step against real data.
- `core.cargo_status` had an undocumented `UNIQUE(status_code)`
  constraint that blocked giving Air's "Finalized and closed out
  shipment" its own dedicated ID (570) with the same English text as
  Ocean's existing 350 — correctly identified by Tolga as an
  unnecessarily restrictive design once cross-mode status reuse is
  expected. Constraint dropped; the primary key on `status_code_id`
  was already the correct uniqueness guarantee.

Full pipeline re-tested after every fix, excluding the one known
data-quality issue in the source file (one customer record, confirmed
erroneous, not yet corrected upstream) — every mechanism verified
working correctly against real data: `airline` stays real text,
`discharge_airport_agent_code` correctly copies it, `master_awb_no`
correctly randomized, both airport fields correctly resolve to the
right decoy locations, `shipment_key`'s 13-character rewrite confirmed
correct end to end including the region suffix, and the output-stage
rename correctly produces the final 22-column output.

## Milestone

Air Phase 1 obfuscation is now fully built and tested. The only
remaining blocker to a real production run is the known
known source-data issue, which correctly and safely
halts the pipeline exactly as designed — not a gap in the pipeline
itself.

## Open items

- [ ] One customer record — confirmed erroneous `ALICI` value in the
      current Air source file; blocks a full real run until corrected
      upstream (Tolga's own words: "will be corrected later on in the
      incoming air files").
- [ ] Fact table — no formal name or schema yet.
- [ ] Contact data — deferred until Phase 5 or explicit request.
- [ ] **Reminder for next session**: discuss renaming Ocean-related
      conversion table files to include "Ocean" in the filename (e.g.
      `ConversionTable-ERPColumnNames.csv` →
      `ConversionTable-ERPOceanColumnNames.csv`), now that Air has its
      own parallel `ConversionTable-ERPAirColumnNames.csv`.
