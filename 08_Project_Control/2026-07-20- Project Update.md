---
title: Project Update
date: 2026-07-20
tags: [vendor-data, core-location, data-prep, excel]
aliases: [2026-07-20-project-update]
status: reference
source: Claude for Excel (Vendor Load Port Data-20260709.xlsx)
related: [[2026-07-19 Project Update]]
---

# Project Update

## Reason

Data-prep work for 32 new vendors, done in Claude for Excel against
`Vendor Load Port Data-20260709.xlsx`, ahead of manual upload to
`vendor_load_port` and `vendor_inland_transport_mode`. Logged here for
a complete daily record — separate from the prior day's directory/ADR
restructuring, different day of work.

## What was done

**`VendorLoadPort` sheet** — filled `Place`, `Place Proper`, `Place EN`
(ASCII/diacritic-stripped), `Place Upper` (Turkish-locale uppercase),
`Nearest Port`, and `Location Type` for the 32 new vendor rows (118–149)
that had only `Vendor Name`/`Vendor ID` populated. Locations drawn from
real Turkish industrial zones/districts not already used elsewhere in the
table, matched to vendor-name hints where available, otherwise spread
across regions to keep the geographic mix balanced.

**`DatabaseTable-VendorLoadMissing` sheet** — built `vendor_id`/`load_port`/
`port_id` for the new vendors, initially via `XLOOKUP` against a
`port-delete` reference table, then re-pointed at the authoritative
`core_location` database export once provided. All 148 rows were refreshed
against it, not just the new 32, following a full re-verification pass.
Values hard-coded to static before upload.

**`DatabaseTable-VendorTRSMissing` sheet** — built `vendor_id`/`function_id`
for all 148 rows, mapping each vendor's `Location Type` from `VendorLoadPort`
to the UNECE terminal function codes in `DatabaseTable-TerminalFunctionC`
(Port → 1, Rail Terminal → 2, Road Terminal → 3). A helper `location_type`
column was used for traceability during the build, then removed once
verified. Values hard-coded to static.

## Data anomaly — Milas (vendor_id 30004)

Row 85 had `vendor_id` 30004, which doesn't exist in `VendorLoadPort` and
doesn't fit the table's 4-digit ID pattern. Flagged for review rather than
guessed at. Confirmed as a typo for **3004** (Milas, Road Terminal); the
correct location details were added to `core.location` in the database
directly. Corrected to 3004 in both `DatabaseTable-VendorLoadMissing` and
`DatabaseTable-VendorTRSMissing` to match `VendorLoadPort` and the updated
`core_location`.

## Open items

- [ ] **Not yet applied to the workbook:** the correct `port_id` for Milas
      is **330**, sourced directly from the database (`core.location`) —
      not derived from any lookup table in the workbook. The prior session
      was cut off before this was written to `DatabaseTable-VendorTRSMissing`
      row 85, due to an ambiguity in how the correction was phrased. Still
      needs to be applied before upload.
- [ ] Manual upload of `DatabaseTable-VendorLoadMissing` and
      `DatabaseTable-VendorTRSMissing` to `vendor_load_port` and
      `vendor_inland_transport_mode` — not yet done as of this export, and
      should wait until the Milas port_id fix above is confirmed in place.
