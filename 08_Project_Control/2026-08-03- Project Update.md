---
title: Project Update
date: 2026-08-03
tags: [phase1-obfuscation, karsi-pozisyon, mbl-no, adr-013, vendor-onboarding]
aliases: [2026-08-03-project-update]
status: reference
source: conversation (2026-08-03)
related: [[2026-07-30 Project Update]]
---

# Project Update

## Reason

Two threads of work today: completing the last two Phase 1 obfuscation
targets (`KARSI POZISYON NO`, `MB/L NO`), and onboarding three new
vendors into `core` schema in a separate session.

## Thread 1 — Phase 1: KARSI POZISYON NO and MB/L NO

**Business rule found to conflict, then redefined.** The originally
specified region-code rule (`TUR`/`CAN`/`AUS`) checked both load-port and
discharge-port country. Verified against the real 2026-07-30 file: 757 of
1,393 rows (54%) matched more than one region simultaneously. Two
load-country-only alternatives were checked and rejected — load-only
makes `AUS` structurally unreachable, since no load port is ever in
AU/CN/JP. **Discharge-country-only** was verified to produce a perfect,
non-overlapping partition across all 10 discharge countries in use, zero
conflicts, zero gaps (699 TUR / 499 CAN / 195 AUS). Documented as
`ADR 013 - Import-Based Region Classification`: Shipping-Worx is
fundamentally an import-based company — region reflects which market a
shipment is landing in, not which port it left from, since every load
port is Turkish/German/Dutch/American and carries no independent
regional signal.

**`KARSI POZISYON NO` step built.** Rewrites in place: positions 1–3 →
customer_id, position 4 → random E/W/S/N, positions 5–10 unchanged,
positions 11–13 → region code via new `ConversionTable-DischargePortRegion.csv`
(port_id → region_code, 23 rows).

**`MB/L NO` step built.** Full replacement: carrier_code (via `HAT ADI`)
+ 8 random digits, via a new carrier-code conversion table (9 carriers,
`core.carrier` codes verified — one typo caught: Toll Group's example
code was given as `TFGH`, actual `core.carrier` value is `TGFH`).

**Cross-run persistence required, then built.** Mid-build, a requirement
surfaced: duplicate real `KARSI POZISYON NO`/`MB/L NO` values (multiple
containers on one booking) must get the same assigned replacement, and
that consistency must hold across days, not just within one run — with
no hard-fail on new values, since a booking can be firm before its MB/L
NO is issued. Confirmed empirically first: every duplicated real value in
the current file already shares the same customer/region/carrier, so a
single persisted assignment per real value is safe. Built
`load_assignment_table()`/`save_assignment_table()` — the one deliberate
exception to `obfuscation_engine.py`'s zero-I/O design — and two new
self-populating files, `Assignments-KarsiPozisyonNo.csv` and
`Assignments-MblNo.csv`, distinct in kind from every other conversion
table in this pipeline: they grow automatically as new real values are
seen, rather than requiring a manual update on a hard-fail.

**Bug found and fixed via actual execution, not just review.** The region
lookup converted its key to a string, but `ConversionTable-DischargePortRegion.csv`'s
`port_id` column reads as `int` from CSV — every lookup was silently
failing. Caught by copying the real `config.py`/`obfuscation_engine.py`
and all conversion tables into a sandbox and running the genuine code
against real production data, not by re-reasoning about it. Fixed by
dropping the unnecessary `.astype(str)`.

**Full verification suite run before handing back, and again against the
real production run:**
- All 8 steps complete cleanly, 1393 rows, 0 errors
- `KARSI POZISYON NO`: 13 chars, 4th char always E/W/S/N, last 3 always
  TUR/CAN/AUS, middle 6 chars unchanged from original — all confirmed
- `MB/L NO`: correct carrier_code + 8-digit format confirmed
- Duplicate real values confirmed mapping to the same assigned value
  (0 inconsistencies, both `KARSI POZISYON NO` and `MB/L NO`)
- **Two independent runs produce byte-identical output** — the actual
  point of the persistence feature, confirmed directly
- A brand-new, never-seen real value confirmed to auto-assign and
  persist rather than hard-fail
- CSV export cross-checked against the xlsx output — all 8 obfuscated
  columns matched byte-for-byte

**Output filenames now include the run timestamp.** At Tolga's request,
`run_phase1_obfuscation.py` appends the run's start time
(`date +%F-%H-%M`) to the output filename — e.g.
`Ocean-20260730-2026-08-03-20-15.xlsx` — so every run produces its own
distinct, trackable file instead of silently overwriting the previous
run's output against the same input date. `phase1_output/` now
accumulates one file per run; no retention/cleanup policy exists yet.

### Complete Phase 1 obfuscation step order (as of this update)

1. `vendor` — vendor name text → vendor_id
2. `customer` — customer name text → customer_id (ALICI)
3. `load_port` — GONDERICI (vendor_id) → YUKLEME LIMANI (port_id)
4. `discharge_port` — ALICI (customer_id) → VARIS LIMANI (port_id)
5. `final_destination` — ALICI (customer_id) → NIHAI VARIS YERI (location_id)
6. `transshipment` — (YUKLEME LIMANI, VARIS LIMANI) pair → TRANSSHIPMENT PORT
7. `karsi_pozisyon` — three-position rewrite, cross-run persisted
8. `mbl` — full replacement, cross-run persisted

Phase 1 now covers every field originally scoped for Ocean obfuscation.

## Thread 2 — Vendor onboarding (separate session)

Three new vendors inserted into `core` schema, full row set across
`vendor`, `vendor_location`, `vendor_load_port`,
`vendor_inland_transport_mode`, and `vendor_payment_terms`:

| vendor_id | Name | Location | Load port | Terminal function | Payment terms |
|---|---|---|---|---|---|
| 7241 | DENİZLİ TEKSTİL SANAYİ A.Ş. | TRDNZ / Denizli | TRIZM (İzmir) | Road terminal | 30 days |
| 8603 | GEBZE OTOMOTİV PARÇALARI SAN. VE TİC. | TRGEB / Gebze | TRYPO (Yılport) | Rail terminal | 15 days |
| 4404 | KAHRAMANMARAŞ İPLİK VE DOKUMA SAN. | TRKCM / Kahramanmaraş | TRISK (İskenderun) | Road terminal | 45 days |

**Data-quality catch:** load port LOCODE `TRYIL` as originally supplied
for vendor 8603 did not match any `core.location` row — resolved to
`TRYPO` / Yılport, confirmed by the requester before insert.

**Identity-column error caught and corrected:** `vendor_location_id`,
`vendor_load_port_id`, and `vendor_inland_transport_mode_id` are all
`GENERATED ALWAYS AS IDENTITY`. The initial script explicitly set these
values and failed (SQLSTATE 428C9 — cannot insert into a generated
column). Corrected to omit them and let Postgres assign, same pattern
established for `core.location`/`core.customer_location` earlier this
project.

**Verified post-commit:** 3/3/3/3/3 row counts across all five tables;
join query confirmed correct FK resolution for all three vendors.

Script: `add_new_vendors_2026-08-03.sql`.

## Open items

- [ ] No retention/cleanup policy for `phase1_output/`'s now-accumulating
      per-run files.
- [ ] `Assignments-KarsiPozisyonNo.csv`/`Assignments-MblNo.csv` will grow
      indefinitely as new real bookings appear — worth revisiting size/
      performance if this becomes a very large file after months of
      daily runs, though not a concern at current volume.
