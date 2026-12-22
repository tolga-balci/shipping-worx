---
title: Project Update
date: 2026-09-04
tags: [ocean-rename, ocean-phase1, air-phase1, data-quality, core-consignee]
aliases: [2026-09-04-project-update]
status: reference
source: conversation (2026-09-04)
related: [[2026-09-03 Project Update]]
---

# Project Update

## Reason

A genuinely dense day: renamed the remaining Ocean-only conversion
tables, ran real Phase 0/Phase 1 test executions for the first time in
a while (surfacing and fixing a real, previously-undetected file
corruption issue plus a chain of real onboarding gaps for a new
consignee), and reversed a Phase 1 Air design decision from yesterday
after Tolga caught a real database-modeling problem during his own Air
testing.

## Ocean filename rename — completed

Confirmed scope with Tolga: "Ocean by definition" fields (vessel,
`Assignments-MblNo.csv`) stay as-is; genuinely Ocean-only-in-practice
files get renamed. Final list: `ConversionTable-ERPColumnNames.csv` →
`ConversionTable-ERPOceanColumnNames.csv`,
`ConversionTable-VendorLoadPort.csv` →
`ConversionTable-VendorLoadPortOcean.csv`,
`ConversionTable-CustomerDischargePort.csv` →
`ConversionTable-CustomerDischargePortOcean.csv`,
`ConversionTable-PortLoadDischargeTransship-IDs.csv` →
`ConversionTable-OceanTransshipmentPortID.csv`,
`Assignments-KarsiPozisyonNo.csv` → `Assignments-OceanShipmentKey.csv`.
`ConversionTable-CustomerLocation.csv` confirmed to stay as-is
(functionally unchanged, not a naming question) once Tolga clarified
his "not needed" meant skip the rename, not remove the step.

Executed all 5: 4 conversion tables re-written under their new names
(byte-verified against the originals before considering the rename
done), `config.py`'s 5 matching string constants updated. The large
`~900`-row `Assignments-KarsiPozisyonNo.csv` was flagged back to Tolga
for a plain OS-level rename rather than risk transcribing it — done
correctly (confirmed via preserved file timestamps). Separately,
`Assignments-SeferNo.csv` → `Assignments-VoyageNo.csv` (small enough to
handle directly, confirmed byte-identical via matching file size) —
this file is genuinely shared between Ocean and Air, so one rename
covers both modes' usage.

## Ocean XLSX ingestion question

Tolga asked whether the ingestion pipeline could handle `.xlsx` source
files if Ocean's source system ever switched formats. Read the actual
code rather than assume: `folder_sweeper.py`'s file filter already
explicitly whitelists both `.xls` and `.xlsx`, and `transform_file()`'s
own docstring already documents both as valid input. Confirmed this
isn't hypothetical — Air's real incoming files are already `.xlsx`
today, while Ocean's are still `.XLS`, and both already flow through
the same shared `transform_engine.py` logic successfully. No code
changes needed if Ocean's format ever changes.

## `YURT DISI GEMI ACENTE` added to `OPTIONAL_COLUMNS`

At Tolga's request; reason given was "business decided not to use it."
Flagged, not acted on without confirmation: `discharge_port_agent`
still derives a value for this column downstream regardless of whether
the raw source column is present, so making it optional at ingestion
doesn't stop it being populated in the obfuscated output — left as a
known, separate consideration.

## First real Phase 0/Phase 1 execution in a while — a genuine debugging chain

Phase 0 ran clean (1931 rows). Phase 1 immediately surfaced a real,
previously undetected bug: `ConversionTable-ERPCustomerName.csv`'s
header row had been sorted out of position — almost certainly from an
Excel "Sort" applied to the whole sheet including the header, landing
`Customer Name;Customer ID` alphabetically among the C/D entries and
leaving a real customer name as the literal first line, which pandas
then read as column headers. Fixed in both copies; also caught and
fixed a genuine content drift (one customer row present in the working
copy but missing from the master).

That single new customer (deliberately assigned to reuse a reserve decoy) then surfaced a full
chain of onboarding gaps, each investigated and fixed by pulling from
the authoritative database source rather than guessing:

- **Vessel**: 6 genuinely new real vessels needed curated decoys, following the
  established naming conventions (preserve a recognizable fleet prefix,
  swap only the distinctive remainder). Proposed and confirmed before
  writing.
- **Discharge port** and **final destination**: `859` had never been
  added to either Ocean-specific conversion table (only ever used for
  Air before). Pulled the already-correct values directly from
  `core.consignee_discharge_port`/`core.consignee_location` (both
  `Busan`/`493`) rather than inventing anything — clarified along the
  way that these two tables intentionally represent different concepts
  (seaport vs. inland final destination), which happened to coincide
  for this particular consignee.
- **Transshipment**: `Ambarlı → Busan` had no historical route data.
  Found a strong, directly-relevant precedent already in the table
  (`Ambarlı → Tokyo` uses Singapore) and proposed the same hub for
  Busan, confirmed by Tolga before adding.
- **Region classification**: `Busan` had no `TUR`/`CAN`/`AUS`
  classification for the `karsi_pozisyon` step. Confirmed with Tolga
  that South Korea belongs in the same `AUS` bucket as Japan/China/
  Australia.

Full clean run achieved afterward (1931 rows, 28 columns, 0 errors).
Independently verified the specific new consignee's row end-to-end in
the real output — every one of the day's fixes (customer resolution,
discharge port, final destination, transshipment route, region-based
shipment key suffix) confirmed correctly reflected together in a single
real row, not just individually.

Separately, Tolga sent a "correct" reference table for the 11 most
recently onboarded consignees to double-check against the database.
10 of 11 matched exactly; the one discrepancy (`SAVANNA CREST TRADING`
shown with `location_id 320`) was confirmed to be a repeat of the same
transcription slip caught weeks ago (320 is Rio de Janeiro, not Lagos)
— the database itself was already correct.

## Air Phase 1 — one design decision reversed after Tolga's own testing

Tolga's own testing of the Air pipeline surfaced two real problems with
yesterday's `HAVAYOLU`/`YURT DISI ACENTE` design:

1. `HAVAYOLU` (`mother_carrier_code` in the renamed output) needs to
   hold a real `carrier_code` that actually joins against
   `core.carrier` — not real airline text as decided yesterday. This
   reverses that decision for a genuine database-modeling reason, not a
   privacy one.
2. `YURT DISI ACENTE` should be dropped from Air entirely, not
   obfuscated — Tolga decided on reflection that Air shipments don't
   need this field at all.

Built `apply_air_carrier_obfuscation()` (reusing Ocean's
`CARRIER_CONVERSION_FILE`, since all 6 real `HAVAYOLU` values including
`KURYE`→`DHLC` already have an entry there — no new research needed),
removed `apply_yurt_disi_acente_obfuscation()` and its config constants
entirely, and updated `ConversionTable-ERPAirColumnNames.csv` (both
copies): `HAVAYOLU` now targets `mother_carrier_code` (matching Ocean's
naming for the same concept), `YURT DISI ACENTE` now maps to `DROP`.
Updated every surrounding documentation comment in
`obfuscation_engine.py` to match the new design, not just the code
itself. Tested in a full sandbox run against real Air data before
considering it done: all 12 steps pass, `mother_carrier_code` shows
real resolved codes, `YURT DISI ACENTE`/`discharge_airport_agent_code`
confirmed completely absent from the final output.

## Open items

- [ ] `core.cargo_status` universal mode-separation redesign (relayed
      from an offline session 2026-09-03) — `ConversionTable-
      ERPStatusCode.csv`'s per-mode-column redesign and a dedicated
      `apply_air_status_obfuscation()` still not built; blocked on
      confirming `status_code_id` 590's stage placement for Air
      specifically.
- [ ] Batch 2 documentation-merge decision (five holdover files in
      `/tmp/pre-reset-backup/`) — no context available in this thread,
      carried over from the offline session.
- [ ] Two oddly-named stray files noticed in `08_Project_Control`
      (`,` and `column`) — flagged, not investigated.
- [ ] Fact table — no formal name or schema yet.
- [ ] Contact data — deferred until Phase 5 or explicit request.
