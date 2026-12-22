---
title: Project Update
date: 2026-08-13
tags: [phase1-obfuscation, vendor-onboarding, data-quality, core-location, transshipment]
aliases: [2026-08-13-project-update]
status: reference
source: conversation (2026-08-13)
related: [[2026-08-11 Project Update]]
---

# Project Update

## Reason

A dense day covering the last remaining obfuscation target (staff), a
schema decision (`office_code`), and a substantial round of real
onboarding — new locations, a pre-built shipper decoy pool, new vessel
decoys, and a new transshipment route — surfaced by running the
pipeline against genuinely new incoming data.

## `office_code` — dropped from pipeline output, noted for later

Confirmed always blank in the raw source and fully derivable from
`KARSI POZISYON NO`'s last 3 characters. Marked `DROP` in
`ConversionTable-ERPColumnNames.csv` rather than carried through the
pipeline. Saved to memory: when the fact table is eventually built,
`office_code` should be a `GENERATED ALWAYS AS (RIGHT(shipment_key, 3))
STORED` computed column, same pattern as `core.location.country_code`
— not manually populated.

## Staff obfuscation — designed, built, and verified end to end

The last remaining obfuscation target. Design decisions, in order:

- **Option A** (ID-based dimension, matching vendor/customer) chosen
  over a simple name-substitution — Tolga is planning decoy HR data
  (salary, training records) in later phases, which needs a real
  `staff_id` to attach to, not just a display-name swap.
- **Shared pool, not two independent lists**: confirmed the same real
  person appears as both account manager and support manager on
  different shipments (8 of 15 real staff, in the actual data) — so
  `core.staff` is one physical table with two role-playing views
  (`account_manager_view`, `support_manager_view`), same pattern as
  `core.shipper`'s three views.
- **`preferred_name_source`**: some staff go by their first name,
  others by their middle name. Added as an explicit `CHECK`-constrained
  column (`'first'`/`'first'` only — `'last'` excluded, since Power BI
  concatenates `preferred_name + last_name` itself), with
  `preferred_name` as a `GENERATED ALWAYS AS ... STORED` column
  resolving which one applies — same generated-column pattern as
  `office_code`'s design and `country_code`.
- **Gender-balanced decoy pool, independent of real gender**: 15 real
  staff extracted from `Ocean-20260810-2026-08-11-19-03.csv` (the raw
  columns hadn't been obfuscated yet, since this step didn't exist).
  Decoys generated avoiding any reuse of real name components (two near-collisions were caught and fixed). Real personal attributes were used only as context for assigning decoys and are not recorded.

`core.staff` (15 rows) and both views built, committed, and verified
independently — including confirming `preferred_name` resolves
correctly for both the `'first'` and `'middle'` cases.
`apply_staff_obfuscation()` built and tested against real production
data: row-level correctness confirmed exactly for both
`PAZARLAMA TEMSILCISI ADI` and `MUSTERI TEMSILCISI ADI`, and critically
— the shared-pool design confirmed working correctly in the pipeline
itself, not just the database: every one of the 8 people appearing in
both roles resolves to the identical `staff_id` in both columns.

## New locations, and a real Postgres quirk explained

Checked and found 4 of 10 requested locations missing (`Bor`, `Çiğli`,
`Gölcük`, `Dilovası`) — all inserted with real UN/LOCODE codes. Also
corrected `Bornova`'s LOCODE (`TRBOR`→`TRBNI`, `TRBOR` was never a real
UN/LOCODE entry).

While verifying, `core.location`'s row count (213) turned out far
smaller than its `location_id` range (1–504) — 291 IDs missing,
in two large contiguous blocks rather than scattered gaps. Investigated
before concluding anything; Tolga confirmed this matches his own
recollection of the identity sequence jumping early in the table's
history without any row ever existing at those IDs — a known, benign
Postgres behavior (`nextval()` calls don't roll back with a transaction),
not data loss. No FK anywhere references the missing range, consistent
with that explanation.

## Shipper decoy pool — built ahead of need, one real collision caught

Tolga pre-built 10 decoy shipper identities at once (not just the 3
originally needed) specifically so future new vendors can draw from
the pool instead of needing a fresh decoy crafted each time. Confirmed
explicitly: decoys are never reused across different real vendors —
when this batch is exhausted, another batch gets built. Saved to
memory as the standing pattern going forward.

One of the 10 proposed `shipper_id`s (8120) turned out to already
belong to a real, unrelated existing shipper — caught before anything
was built, corrected to 7489. All 10 shippers (name, location, load
port, terminal function, payment terms — 5 related tables each) built,
committed, and independently verified.

3 of the 10 were then used to resolve the day's original vendor
hard-fail (three vendor names), leaving 7 in reserve.

## Vendor conversion table — real drift found and fixed

Regenerating `ConversionTable-VendorLoadPort.csv` from the database
(now 166 rows, all 10 new shippers included) surfaced a file-size
mismatch between the working and master copies of
`ConversionTable-ERPVendorName.csv` that turned out to be real, not
cosmetic: one vendor entry pointed to `shipper_id` 5027 in the
master copy — a `shipper_id` that doesn't exist in `core.shipper` at
all, confirmed by querying the database directly. Corrected to 6164
(the value already in active use by the working copy, and a real,
valid shipper). Two other rows missing from master entirely were also
added. Both copies are now genuinely in sync, not just today's
additions.

## 13 new vessel decoys, zero collisions

A fresh incoming file surfaced 13 unmapped `YUKLEME GEMISI` values.
Generated following the same established logic (carrier prefix
preserved, same-theme substitution for the remainder), verified with
zero collisions both internally and against the full existing
426-entry table. Caught and corrected one own mistake mid-edit — an
edit draft would have accidentally deleted an unrelated existing row
(a vessel row) — fixed before applying.

## New transshipment route

`10_312` (Asyaport → Vancouver) was a never-before-seen port pair.
Rather than pick an arbitrary hub, checked the existing table first:
all 5 other Turkey→Vancouver routes (from 5 different Turkish load
ports) consistently route through the same transshipment port (493,
Busan). Added `10_312` using the same hub, preserving that
consistency rather than introducing a new one.

## Open item — first thing tomorrow

Pipeline hard-failed on `DURUM ADI = 'Mailler Softa Eklend'` — not in
`ConversionTable-ERPStatusCode.csv`. Flagged as tomorrow's first
to-do rather than resolved today. Likely the same category of issue as
the 2026-08-11 `erp_status_truncated` mismatches (reference file
lagging real ERP wording) — needs checking whether this is a
genuinely new status or a variant of an existing one before it's added.

## Open items carried forward

- [ ] `DURUM ADI = 'Mailler Softa Eklend'` — first to-do tomorrow.
- [ ] Output-stage column rename in `run_phase1_obfuscation.py` — still
      the deliberate last step before database import.
- [ ] `load_port_agent`/`discharge_port_agent`/`transshipment_port_agent`
      — source columns confirmed, not yet wired in.
- [ ] Fact table — no formal name or schema yet.
- [ ] `customer_contact` — deferred, revisit only if CRM data comes
      into scope.
- [ ] Minor cleanup: superseded conversion-table drafts in
      `06_Datasets/Company Data/` with no working-directory counterpart
      (noted 2026-08-11).
