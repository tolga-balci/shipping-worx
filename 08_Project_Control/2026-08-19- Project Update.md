---
title: Project Update
date: 2026-08-19
tags: [air-obfuscation, core-location, core-staff, data-quality]
aliases: [2026-08-19-project-update]
status: reference
source: conversation (2026-08-19)
related: [[2026-08-18 Project Update]]
---

# Project Update

## Reason

Kickoff of Air dataset work, immediately following Ocean Phase 1's
completion the day before. Started with a full gap audit against the
real Phase 0 Air output, then worked through Tolga's clarifications
field by field.

## Full Air obfuscation gap audit

Checked every obfuscation-relevant field in `Air-20260818.csv` against
existing conversion tables and `core.*` reference data. Two fields
needed zero new work (`IS TIPI`'s `310`/`330` and `OPERASYON SUBE
KODU`'s `80` already valid). Everything else had real gaps, catalogued
clearly rather than guessed at:

- **Staff**: several real names were badly corrupted (missing Turkish
  diacritics and, in some cases, entire letters) (four staff names). Flagged as a likely
  Air-specific encoding issue rather than assumed.
- **Vendor/customer**: 4 vendors and 5 customers unmapped.
- **Carrier (`HAVAYOLU`)**: codes for all 5 real airlines already exist
  in `core.carrier` — just missing exact-text rows in the CSV lookup.
  `KURYE` ("courier" in Turkish) flagged as not a specific airline,
  needing Tolga's judgment.
- **`YURT DISI ACENTE`**: unlike Ocean's equivalent field (confirmed
  meaningless placeholder text), Air's real values include some that
  read as genuine companies (e.g. one Chicago agency) and some
  confirmed real but excluded from every table and obfuscated output
  entirely, per Tolga's direction — flagged as needing its own fresh
  design decision, not an assumption that Ocean's rule applies.
- **Status (`DURUM ADI`)**: only 1 of 6 real values matched the
  Ocean-built table — strong signal Air runs on a distinct, flight-based
  status vocabulary.
- **Airports**: several airport cities already resolve to existing
  seaport-context `core.location` entries; 6 were missing entirely.
  Flagged as a genuine design question (reuse city-level locations, or
  need airport-specific entries) rather than assumed either way.

## Tolga's clarifications, worked through

- **Staff**: two of the four were confirmed as existing staff with corrupted raw text; the other two as genuinely new people needing new decoy identities.
  Decoys proposed and built: `core.staff` now has 17 people (8M/9F).
  Conversion table updated — caught and fixed a real mistake before it
  became a bug: initially keyed the new entries to the *corrected* real
  names rather than the *raw, corrupted* text that actually appears in
  the source file, which would have hard-failed on every real row.
- **`KURYE`**: confirmed to resolve to `DHLC` (DHL Express).
- **`YURT DISI ACENTE`**: confirmed logic — default to the row's own
  resolved `HAVAYOLU` carrier_code (covers `KURYE` automatically), with
  an override only for genuine third-party agents; two other real
  values were confirmed as real company names that must never appear
  in any table or obfuscated output.
- **Air status**: confirmed rolling into the same 4 existing stages,
  to be added directly into `core.cargo_status` rather than a separate
  table — 4 new statuses proposed (Flight departed, Updated flight information, Flight landed, Uploaded documents),
  stage assignment left open pending confirmation.
- **Airports**: confirmed a separate `core.airport` table linking to
  `core.location`, rather than folding airport-specific data into
  `core.location` directly.

## `core.location` — two real corrections, 27 new entries

While inserting new locations for airports and Turkish provinces,
found the exact same mistake pattern twice: a smaller place had been
wrongly assigned its province capital's own UN/LOCODE.

- **`TRTEK`**: was assigned to `Asyaport` (a terminal within Tekirdağ
  province), but `TRTEK` is actually Tekirdağ city's own real code.
  Corrected `location_id` 10's name to `Tekirdağ` — confirmed this has
  no functional impact anywhere downstream, since every existing
  conversion table only ever uses `location_id` numerically, never the
  descriptive text.
- **`TRNIG`**: same pattern — was assigned to `Bor` (a town within
  Niğde province), corrected `location_id` 501 to `Niğde`.

27 new locations added across two batches: 22 (5 international
airports/cities + 17 Turkish provinces) and a follow-up batch of 5 more
Turkish provinces (Yalova, Bitlis, Gümüşhane, Karaman, Yozgat).

## Open items carried into today

- [ ] Vendor: 4th `shipper_id` still needed (only 3 of 4 missing
      vendors had an assigned ID).
- [ ] Customer: 3 decoy names proposed and collision-checked, held
      pending Tolga's consistency review — not yet committed.
- [ ] `YURT DISI ACENTE`'s carrier_code entries for third-party agents not yet
      researched.
- [ ] Air status stage assignments not yet confirmed.
- [ ] Airport table schema not yet finalized/built.
