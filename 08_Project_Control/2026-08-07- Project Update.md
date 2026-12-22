---
title: Project Update
date: 2026-08-07
tags: [core-carrier, data-quality, vendor-onboarding, customer-onboarding, transshipment]
aliases: [2026-08-07-project-update]
status: reference
source: conversation (2026-08-07)
related: [[2026-08-06 Project Update]]
---

# Project Update

## Reason

A wide day: closing out yesterday's DMAL/DZNA open item (which turned
into a full DHL and `history.shipments_archive` consistency pass),
pivoting away from a messy `SEFER NO` obfuscation attempt toward vessel
name obfuscation instead, and propagating yesterday's `core.shipper`/
`core.consignee` rename into every remaining document that hadn't
caught up yet.

## DHL and archive consistency — DMAL/DZNA closed out

Confirmed both `DMAL` and `DZNA` have zero shipment history and were
dropped entirely rather than added as unused placeholder rows. `DGIE`
and `DHLG` (both ocean, with real history) were renamed to "DHL GLOBAL
FORWARDING" in `core.carrier`; `DHLC` (air) renamed to "DHL EXPRESS".
All 34 `DGIE` rows in `history.shipments_archive` were migrated to
`DHLG`, names updated to match.

Two further archive inconsistencies were found and fixed the same day:

- **`office_code` and `shipment_key`**: the original plan (a simple
  `USA`→`CAN`, `CHN`→`AUS` rename) didn't survive contact with the real
  data — two additional real values (`DEU`, `NLD`) weren't accounted
  for, and the two columns didn't always agree with each other or with
  actual discharge country. Resolved by recomputing both directly from
  `discharge_port` per ADR 013, rather than a partial rename. Verified
  afterward: 0 mismatches between the two columns across all 111,906
  rows.
- **`customer_id`/`vendor_id`**: discovered via FK inspection that these
  columns already pointed at `core.consignee`/`core.shipper`
  respectively — the column *names* were simply never updated during
  yesterday's rename, since that rename only touched the two dimension
  tables and their own children, not this fact-adjacent archive table.
  Renamed to `consignee_id`/`shipper_id` to match, along with
  `feeder_origin_etd`→`feeder_sail_date` and `master_bl`→`master_bl_no`,
  plus all four related constraints.

## Vessel name obfuscation — built ahead of `SEFER NO`

`SEFER NO` (voyage number) was investigated first, per the original
housekeeping request. Its real-world format turned out to be
significantly messier than `KARSI POZISYON NO`'s fixed shape — at least
9 distinct structural patterns, some with a genuine trailing direction
letter, others with a coincidental N/S/E/W letter embedded inside an
unrelated carrier-prefix code (`AS610R`, `NL549R`). Rather than force a
fragile per-character classification rule onto ambiguous data, the
approach shifted to obfuscating vessel names (`YUKLEME GEMISI`) instead
— a smaller, cleaner, bounded problem (287 real vessels total vs. an
effectively unbounded and structurally inconsistent target), and
individually identifiable in its own right (real ship names are
trackable via public AIS/vessel-tracking systems).

A key discovery during this work: `history.shipments_archive.mother_vessel_name`
**already holds decoy names**, not real ones — the archive-side
obfuscation for vessels was already complete from prior work. This
avoided duplicating finished work; what was actually needed was the
forward-looking real-to-decoy conversion table for the live pipeline.

`ConversionTable-ERPVesselName.csv` was built combining three existing
sources of prior work (a structurally broken but internally consistent
sheet, cross-validated 122/123 pairs against the archive's own decoy
set with zero conflicts; two supplementary sheets covering the same
established thematic style — preserve carrier/line prefix, substitute
the distinctive remainder with a same-theme alternative), resolving 3
decoy collisions that emerged from combining independently-drafted
sources, and generating exactly 1 fresh decoy where no prior source
existed. Final result: 287 real vessel names, 0 collisions, written to
both the pipeline working copy and the master copy.

`SEFER NO` obfuscation itself was **not** dropped, on reflection — with
vessel names now separately obfuscated, the residual traceability risk
from `SEFER NO` alone is much lower, so a lightweight treatment fits: a
persisted, cross-run-consistent digit randomization (every digit
replaced, every letter left untouched, matching `MB/L NO`'s
already-established pattern). Design agreed but explicitly deferred to
next week, not built this session.

## Documentation caught up to yesterday's schema rename

**ADR 012** patched: status changed to superseded (naming only) — the
underlying ID-based-relationship decision remains fully valid, only the
specific table/column names it references are stale.

**ADR 014** finalized with two corrections: `discharge_port_agent`'s
real source column is `YURT DISI GEMI ACENTESI` (not `ACENTE`, a typo
caught and fixed), and two sequencing decisions were confirmed and
recorded — the output-stage column rename in `run_phase1_obfuscation.py`
is deliberately the last pipeline step, built only once obfuscation is
fully finalized and immediately before database import; vessel name
obfuscation must run *before* import, since no data manipulation is
wanted afterward.

**`ConversionTable-ERPColumnNames.csv`** was cross-checked against the
newly-renamed archive: 4 previously-flagged mismatches turned out to
already be resolved by today's archive renames, and one remaining typo
(`YURT DISI GEMI ACENTE`) was fixed to match ADR 014.

**The onboarding checklist and both saved validation queries**
(`03_Database/Validation/`) were fully rewritten for `shipper`/
`consignee` terminology — not just table/column names, but a new
disambiguation note explaining that the checklist's "consignee"
workflow (`ALICI`) is a different thing from ADR 014's new `customer`
*role* (`MUSTERI ADI`, which maps to the `shipper` pool) — the exact
naming collision ADR 014 itself flagged as a risk, now made concrete in
the document most likely to be used as a live runbook. All three files
were re-run against the real database afterward and confirmed working,
not just visually reviewed.

## Open items reviewed

- [ ] `customer_contact` remains deferred — to be revisited only if
      Shipping-Worx expands to include CRM data.
- [ ] Fact table schema — shaping up from the `DROP` columns already
      identified in `ConversionTable-ERPColumnNames.csv`, but no
      formal name or full schema yet.
- [ ] Output-stage column rename in `run_phase1_obfuscation.py` — still
      not built; confirmed as the deliberate last step before import.
- [ ] `load_port_agent`/`discharge_port_agent`/`transshipment_port_agent`
      — source columns confirmed, not yet wired into any obfuscation
      step.
- [ ] Vessel name obfuscation — conversion table complete, not yet
      wired into `config.py`/`obfuscation_engine.py`; must run before
      database import per this session's sequencing decision.
- [ ] `SEFER NO` obfuscation — design agreed, explicitly deferred to
      next week.
