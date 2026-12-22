---
title: Project Update
date: 2026-07-30
tags: [phase1-obfuscation, discharge-port, transshipment, core-location, database-backup, critical]
aliases: [2026-07-30-project-update]
status: reference
source: conversation (2026-07-30)
related: [[2026-07-28 Project Update]]
---

# Project Update

## Reason

Continuation of the Phase 1 port obfuscation work. With the
vendor_location, customer_location, and customer_discharge_port reference
data completed in the prior session, work resumed on wiring the
remaining port-related fields (`VARIS LIMANI`, `NIHAI VARIS YERI`,
transshipment routing) into the Phase 1 obfuscation engine, running the
pipeline end to end for the first time, and resolving every issue that
surfaced along the way.

## What was done

**`VARIS LIMANI` (discharge port) obfuscation step built.** New
conversion table `ConversionTable-CustomerDischargePort.csv` generated
directly from `core.customer_discharge_port` (34 rows, full coverage
confirmed). `apply_discharge_port_obfuscation()` added to
`obfuscation_engine.py`, mirroring the existing `load_port` step exactly:
keyed on `ALICI` (customer_id), writes into `VARIS LIMANI`. Registered in
`OBFUSCATION_STEPS`, ordered after `customer`.

**`NIHAI VARIS YERI` (final destination) obfuscation step built.** New
conversion table `ConversionTable-CustomerLocation.csv` generated from
`core.customer_location` (34 rows). `apply_final_destination_obfuscation()`
added, same cross-column pattern as discharge_port, ordered after
`customer`.

**Transshipment port obfuscation step built.** Two design decisions made
before building: a brand-new `TRANSSHIPMENT PORT` column was added rather
than renaming `VARIS ULKESI` (kept untouched, consistent with every other
step's rule of never altering the DataFrame's shape); and a new
composite-key helper, `_apply_pair_mapping_to_new_column()`, was added to
support looking up a `(load_port_id, discharge_port_id)` pair rather than
a single key column. Conversion table
`ConversionTable-PortLoadDischargeTransship-IDs.csv` built from
`history.shipments_archive`'s distinct triples, resolved to `location_id`
via `core.location`.

**Data-quality gap found and resolved: 12 of 23 real transshipment hub
names had no `core.location` entry.** Real UN/LOCODEs researched and
verified for: Algeciras (ESALG), Balboa (PABLB), Cartagena (COCTG —
Colombia, not Spain), Colombo (LKCMB), Jebel Ali (AEJEA), Marsaxlokk
(MTMAR), Port Klang (MYPKG), Busan (KRPUS), Sines (PTSIE), Singapore
(SGSIN), Tanger Med → later corrected to Tangier Med (MAPTM), Valencia
(ESVLC). All 12 inserted into `core.location` (location_id 486–497).

**Naming consistency: Pusan → Busan.** `history.shipments_archive` used
the pre-2000 romanization "Pusan" (6 routes, 60,364 rows); corrected to
match `core.location`'s "Busan" as an ADR_003 exception, same pattern as
the earlier "Pusa"→"Pusan" typo fix.

**Database backup/restore verification performed** ahead of running
Phase 1 end to end for the first time: full backup of `shipping_worx`
restored onto a disposable Docker container, verified via `COUNT(*)`
against `history.shipments_archive` and `core.location`.

## First end-to-end Phase 1 run — three issues found and fixed

**Run 1 (Ocean-20260719.xlsx): raw crash.** `_apply_pair_mapping_to_new_column()`
crashed on `astype(int)` when a row's `VARIS LIMANI` still held un-obfuscated
text ("COLUMBUS"). Root cause: a booking with `ALICI` null had been
correctly skipped by `discharge_port` (null key = skip, not an error), but
the raw text this left behind was not itself checked for being numeric
before the transshipment step tried to use it. Fixed by coercing with
`pd.to_numeric(errors="coerce")` and raising a proper
`ObfuscationValidationError` on non-numeric values instead of crashing.

**Root cause of the null `ALICI`, once traced to source data: a cancelled
booking.** The offending row had `HAT ADI = "IPTAL"` (Turkish: cancelled)
with no vessel, no sailing date, and no customer assigned — not a data
gap, a cancelled reservation that should never have reached Phase 1.
Scoped: 4 total `IPTAL` rows in the file, only 1 with null `ALICI`.
Decision: exclude both `IPTAL` and `AVATAR` bookings at Phase 0. `IPTAL`
added to the existing `ROUTE_EXCLUSIONS` list in `config.py` (already
filters `HAT ADI` via case-insensitive substring match) — no new code
needed, reused the existing mechanism `AVATAR` already used.

**Run 2 (Ocean-20260730.xlsx, post-exclusion, post-Busan-fix): clean
`ObfuscationValidationError`, 29 unmapped `(load_port_id,
discharge_port_id)` pairs** — genuinely new routes with no archive
history. Decoded all 29: 12 involved the previously-known zero-history
ports (Evyap, Yarımca, Yılport on load; New York, Osaka, Port Botany on
discharge — appearing in live data exactly as anticipated on 2026-07-28),
17 were new combinations of otherwise-known ports.

**Self-caught bug while researching hub assignments: a silent `INNER
JOIN` drop.** Verifying the 67 archive-derived rows with a proper `LEFT
JOIN` (rather than trusting the earlier `INNER JOIN`-based build) revealed
`Gemlik → Santos → Tangier Med` had been silently dropped from the
conversion table — `core.location` had been given the official UN/LOCODE
name "Tanger Med" while the archive spells it "Tangier Med". Corrected
`core.location` to "Tangier Med" to match the archive (lower-risk than
touching the frozen archive again), rebuilt the conversion table with
`LEFT JOIN` verification this time. Restored the true archive count of 67
distinct routes (an earlier "68 rows" claim during troubleshooting was
simply a miscount — 67 was always correct, one row had just gone
missing).

**28 remaining new routes assigned synthetic transshipment hubs** —
route-only, not derived from real shipment history (none exists for
these), explicitly inferred from carrier-alliance geography and
deliberately varied across different alliance hubs (Algeciras, Valencia,
Jebel Ali, Singapore, Port Klang, Busan, Colombo, Rotterdam, Balboa,
Port Said) rather than defaulting to one or two, per instruction that
deep research wasn't warranted for obfuscated data. Final conversion
table: 95 rows (67 real + 28 synthetic), zero duplicate pair keys.

**Run 3: clean.** All six steps completed, 1393 rows in, 1393 rows out,
0 errors.

## Output independently verified against the actual file (not just the log)

- `TRANSSHIPMENT PORT`: new int64 column, 0 nulls.
- `VARIS ULKESI`: confirmed completely untouched, still real text.
- Every one of the 1393 rows' `TRANSSHIPMENT PORT` value cross-checked
  against the conversion table directly — 0 mismatches.
- Direct-service routes (e.g. Savannah/Seattle/Los Angeles → Rotterdam)
  confirmed to correctly show `TRANSSHIPMENT PORT == VARIS LIMANI`, no
  special-case code required.

## Post-run reconciliation checks

- Confirmed **no `vendor_load_port` locations in APAC** (Turkish/German/
  Dutch/US load ports only); **9 `customer_discharge_port` locations in
  APAC** across China, Japan, and Australia.
- Load port countries: TR, US, DE, NL (4). Discharge port countries: AU,
  BR, CA, CN, EG, JP, KE, NG, NL, US (10). Netherlands and US appear on
  both sides (Rotterdam is both a load and discharge location) — flagged
  as worth accounting for in any BI logic assuming mutual exclusivity.

## Complete Phase 1 obfuscation step order (as of this update)

1. `vendor` — vendor name text → vendor_id
2. `customer` — customer name text → customer_id (ALICI)
3. `load_port` — GONDERICI (vendor_id) → YUKLEME LIMANI (port_id)
4. `discharge_port` — ALICI (customer_id) → VARIS LIMANI (port_id)
5. `final_destination` — ALICI (customer_id) → NIHAI VARIS YERI (location_id)
6. `transshipment` — (YUKLEME LIMANI, VARIS LIMANI) pair → TRANSSHIPMENT PORT (new column, location_id)

`VARIS ULKESI` remains untouched throughout. `ROUTE_EXCLUSIONS` now
excludes both `AVATAR` and `IPTAL` at Phase 0.

## Open items

- [x] Carrier-specific transshipment research remains undone by design —
      current implementation is route-only, confirmed adequate for
      obfuscation purposes per 2026-07-30 direction; not a gap requiring
      further action unless requirements change.
- [x] The 28 synthetic transshipment hub assignments are inferred, not
      empirical — **closed 2026-07-30.** Acceptable as-is: this is
      obfuscated data, not a production routing system, so empirical
      precision isn't the bar here. No further action planned unless real
      carrier routing data becomes available on its own.

## Next steps (Phase 1, continuing)

Four new obfuscation targets identified for the next session:

- `KARSI POZISYON NO`: first 3 characters (LEFT 3) → replace with the
  row's `customer_id`.
- `KARSI POZISYON NO`: last 3 characters (RIGHT 3) → region code, derived
  from load/discharge port country_code:
  - `TUR` if load country ∈ {TR, DE, NL} or discharge country ∈ {EG, KE, NG, NL}
  - `CAN` if load country ∈ {US} or discharge country ∈ {BR, CA, US}
  - `AUS` if discharge country ∈ {AU, CN, JP}
- `KARSI POZISYON NO`: 4th character (LEFT 4) → replace with a random
  choice of E/W/S/N.
- `MB/L NO`: replace with `carrier_code` + 8 random digits.
