---
title: Shipping-Worx Daily Update 2026-07-17
date: 2026-07-17
tags: [shipping-worx, project-update, phase-0, air-consolidation, postgresql, critical]
aliases: [shipping-worx-daily-update-2026-07-17]
status: active
source: conversation (2026-07-17)
related: [[2026-07-16 Phase 0 Major Update]]
---

# Shipping-Worx Daily Update 2026-07-17

## Reason

Continuation of the prior update — that note left three items open: air Phase 0 not started, the archive-index cardinality query still pending, and fact table design newly unblocked but not begun. This note closes all three, plus a full legacy-reference cleanup and a correction to a wrong claim from an earlier session.

## 1. Phase 0 — Air Consolidation

**Goal**: mirror `run_phase0_ocean_consolidation.py` for air source files, producing a flat consolidated Excel workbook ahead of Phase 1 obfuscation.

**Work done**:
- Built `run_phase0_air_consolidation.py`, reusing `AirFileTransformEngine` (`transform_engine_air.py` — present in project knowledge but not yet deployed to disk; deployed this session), `DataAggregatorAndDeduplicator`, and `FolderSweeper`.
- Tested first against synthetic files in a sandbox (cross-file override, day-first date parsing, header-row-0 detection) before touching real data.
- Ran against the real air source folder: 41 files, all matched the assumed `DDMMYYYYHHMM_suffix.xlsx` filename pattern, zero schema errors.

> [!Warning] Silent bug found via the new duplicate guard (see §2)
> `AIR_DEDUP_KEY` was set to `"MAWB NO"`, inherited unchanged from the old project's `config.py`. Real data showed this was wrong: a Master Air Waybill legitimately consolidates multiple distinct shipments — one real MAWB had 3 rows with 3 different `YUK NO` values in a single file (confirmed by manual inspection). The old key was silently discarding 2 of every 3 such rows, no error, no warning, just fewer rows than there should have been. Fixed by switching `AIR_DEDUP_KEY` to `"YUK NO"` — the same identifier already used for ocean. Re-verified in sandbox and against real data; the same MAWB now correctly produces 3 separate rows.

**Verified output**: `Air-20260717.xlsx`, 13 unique shipments from 41 files, `YUK NO` uniqueness 13/13, `office_code` empty throughout, zero duplicate-guard warnings on the corrected key.

**Status**: Phase 0 complete for both ocean and air.

## 2. Data integrity guard added to `data_aggregator.py`

Added a check for duplicate `dedup_key` values *within a single file* (distinct from the same key recurring across files, which is normal and expected — that's what the newest-file-wins dedup logic is for). On collision, logs a `WARNING` naming the exact key instead of silently dropping rows.

Verified in sandbox with a synthetic intra-file duplicate before deploying — confirmed it fires correctly and still resolves to one row without crashing. This guard is what surfaced the `AIR_DEDUP_KEY` bug in §1; without it, the wrong dedup key would have kept silently discarding real shipments with no visible signal anything was wrong.

## 3. Legacy "previous project" cleanup

The codebase was inherited from an unrelated prior project. Removed all remaining traces:

- `DB_DIR`/`SQLITE_PATH`/the legacy SQLite file — this project's database is PostgreSQL, not SQLite. Removed entirely, not just deprecated.
- `PIPELINE_NAME`/`LOGGER_NAME` renamed from the legacy project prefix to `ShippingWorx_*`.
- All employer-name prose references genericized across `config.py`, `transform_engine.py`, and both `run_phase0_*` runners. The literal `_MES.xlsx` filename suffix was left untouched — it's a real, unavoidable part of actual filenames, not a branding reference.
- Stale docstring mentions of `run_data_aggregator.py`, `run_air_aggregator.py`, and the old `.bat` files removed from `folder_sweeper.py`, `transform_engine.py`, `data_aggregator.py`, and both runners. One instance in `folder_sweeper.py` was missed on the first pass and only caught during the project-knowledge sync check (§4) — fixed.
- Output naming changed from the Turkish-branded `Deniz_Yuk_Listesi`/`Hava_Yuk_Listesi` to `Ocean`/`Air` (filename prefix and internal sheet name both), ahead of Phase 1 obfuscation.

`02_Processing/06_Datasets` (the empty duplicate source-folder artifact identified last session) has been manually deleted.

## 4. Project knowledge sync check

Compared live disk state against project knowledge; found it substantially stale (pre-dated this session's fixes, plus still carrying four files — `run_data_aggregator.py`, `run_air_aggregator.py`, and two `.bat` files — that no longer belong to this project). Re-uploaded by Tolga; re-verified by diffing specific markers (`PROCESSING_DIR`, `AIR_DEDUP_KEY`, `_mode_str`, `intra_file_dupes`, etc.) between the upload and the live files. One residual leftover found and fixed (§3).

## 5. `history.shipments_archive` index finalization

**Cardinality query run for real** against production via direct DB connection (not a sample):

| Column | Distinct values | Rows/value | Selectivity |
|---|---|---|---|
| `customer_id` | 32 | 3,496 | 3.12% |
| `vendor_id` | 68 | 1,646 | 1.47% |
| `feeder_load_port` | 25 | 4,476 | 4.00% |
| `mother_carrier_name` | 38 | 2,945 | 2.63% |
| `shipment_freight_type` | 3 | 37,302 | 33.3% |
| `shipment_key` | 2,045 | 54.7 | 0.05% |

Total table: 111,906 rows.

> [!Important] Correction to a prior session's claim
> The last archive-indexing session claimed `feeder_load_port` and `mother_carrier_name` were "low-cardinality by nature — trust regardless of sample size," based on a 200-row sample showing only 2 ports and 4 carriers. The real numbers are 25 and 38 — an order of magnitude higher, and both actually qualify as legitimate leading-index candidates by the same selectivity math as `customer_id`/`vendor_id`. The small sample was trusted inconsistently: the same skepticism applied to `customer_id`/`vendor_id` should have applied here too.

**Final DDL written**: 3 composite covering indexes (`feeder_origin_etd`, `customer_id`, `vendor_id` as leading columns, each `INCLUDE`-ing the rest), 4 index drops (`ix_hist_customer`, `ix_hist_vendor`, `ix_hist_departure_date` — superseded by the composites — plus `ix_hist_booking_vendor`, confirmed unused), `CLUSTER` on the `feeder_origin_etd` composite, and a one-time `VACUUM (FREEZE, ANALYZE)`.

**Status**: DDL executed and verified directly against the live database (2026-07-17) — run independently via pgAdmin ahead of the planned execution step, confirmed retroactively after the fact. All three composite covering indexes exist exactly as designed; `ix_hist_customer`, `ix_hist_vendor`, `ix_hist_departure_date`, and `ix_hist_booking_vendor` are confirmed dropped; `ix_hist_shipment` correctly retained; table is physically clustered on `idx_shipments_archive_etd_covering`; `last_vacuum`/`last_analyze` both timestamped 14:20 the same day, `relfrozenxid` reset to 1197 confirming the freeze took effect.

## Open Threads

- [x] Execute the finalized `history.shipments_archive` index DDL (§5) — executed and verified against the live database.
- [ ] Phase 1 (obfuscation) design — scope, reversibility, and `office_code` source all still open, not yet started.
- [x] Cardinality query for archive indexing — done, see §5.
- [x] Fact table design — closed, untracked. Resolves implicitly once Phase 1 obfuscation defines the actual output shape; not a separate deliverable.
- [x] `transform_engine.py` header audit — closed. Zero schema errors across 71 ocean + 41 air real files stands as the audit evidence.
- [x] Phase 0 air consolidation — closed, see §1.
