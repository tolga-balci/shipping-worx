# ADR 022 - Phase 0 Deduplicates On Booking Year And Cargo Number

- **Status:** Accepted
- **Date:** 2026-12-22
- **Scope:** `data_aggregator.py` (ocean and air Phase 0)
- **Related:** ADR 003 (Type 1 latest-only model), ADR 016 (`shipment_id`), ADR 020
- **Ticket:** SHWX-00109

## 1. Context

Phase 0 reads every export in the incoming folder. The same shipment appears in many exports, so it keeps one record per shipment and lets the newest export win. The key was the cargo number (`YUK NO`) alone.

The ERP restarts cargo numbers every year (ADR 016). When a new year reuses a number, the key treated the new shipment as a newer version of the old one and dropped the older record. In the December 2026 data this removed 47 valid shipments: 47 cargo numbers existed under two booking years, and only the 2026 booking survived. Phase 1 builds `shipment_id` from the booking year and the cargo number, so it would have kept both; Phase 0 had already removed one.

## 2. Options Considered

| Key | Result on the raw exports (258 ocean files, 2,700 shipments) |
|---|---|
| Cargo number | Drops 47 valid shipments (the defect) |
| Booking year + cargo number | One record per shipment, the 47 stay |
| Booking year + cargo number + `shipment_key` | `shipment_key` (the counterpart position, raw column `KARSI POZISYON NO`) changes between exports for 793 of the 2,700 shipments; this key would keep 807 older versions next to the newer ones, and the fact tables would count them twice |

## 3. Decision

Phase 0 deduplicates on **booking year + cargo number** for ocean and air. The booking year is the year of the booking date (`ACILIS_TARIHI`), the same source ADR 016 uses for `shipment_id`. The newest export still wins.

`shipment_key` is not part of the key because it is not stable over time. It may be used where it cannot change which shipment a row belongs to, for example when the loaders compare an incoming shipment with a stored one (SHWX-00105).

A row without a readable booking date is deduplicated on the cargo number alone, and a warning names the count. Phase 1 already stops on a missing booking year.

## 4. Consequences

- On the current raw exports ocean Phase 0 returns 2,574 rows instead of 2,524 in the 2026-12-17 file. Air returns the same 52 rows: it has no reused cargo numbers.
- The fact tables change only after Phase 0, Phase 1, the split and the loads are run again. A load replaces the shipments named in its files, so the 24 shipments removed on 2026-12-22 by SHWX-00104 come back, along with the other shipments that had been dropped.
- Tolga runs the loads.

## 5. Verification

`test_phase0_dedup.py` runs the aggregator on small tables: the same cargo number in two booking years stays as two shipments; the same year and cargo number in two files keeps the newest; a changed `shipment_key` does not create a second record; a row with no booking date and a missing date column are handled. A read-only run over the real exports confirmed the row counts above and no remaining duplicate of year and cargo number.
