---
title: Project Update
date: 2026-08-06
tags: [core-carrier, data-quality, core-location, vendor-onboarding]
aliases: [2026-08-06-project-update]
status: reference
source: conversation (2026-08-06)
related: [[2026-08-05 Project Update]]
---

# Project Update

## Reason

Continuation from 2026-08-05's open item (DMAL/DZNA carrier
classification), which resolved into a full DHL carrier consolidation,
a related `history.shipments_archive` consistency fix on office codes,
and — separately — the start of a larger terminology correction:
renaming `core.vendor`/`core.customer` to match actual freight
logistics roles.

## DHL carrier resolution — DMAL/DZNA open item closed

Investigation (via `psql`, since the Postgres MCP connector was down
for most of today) found the real root cause of the original DHL
ambiguity: `DGIE` (34 ocean shipments), `DHLG` (9 ocean shipments), and
`DHLC` (3 air shipments) all shared the identical generic name "DHL" in
`core.carrier`. DMAL and DZNA — the two codes raised yesterday — turned
out to have **zero shipment history**; they were dropped entirely
rather than added as unused rows.

Resolution: `DGIE` and `DHLG` renamed to "DHL GLOBAL FORWARDING",
`DHLC` renamed to "DHL EXPRESS" in `core.carrier`. All 34 `DGIE` rows
in `history.shipments_archive` were migrated to `DHLG` (both
`mother_carrier_code` and `mother_carrier_name`), consolidating ocean
DHL onto a single code with a name matching `core.carrier`. Confirmed
directly (not assumed) that no pipeline file — `config.py`,
`obfuscation_engine.py`, or the carrier-code conversion table —
references `DGIE` anywhere; DHL only ever appears in
`YURT ICI GEMI ACENTESI`, which remains out of scope since ADR 014 was
withdrawn 2026-08-05.

## `office_code` / `shipment_key` consistency — plan revised against real data

The original plan (rename `USA`→`CAN`, `CHN`→`AUS` in both
`office_code` and the last 3 characters of `shipment_key`) didn't
survive contact with the actual data: both attributes turned out to be
independent of each other and of discharge country, with two
additional real values (`DEU`, `NLD`) the simple rename didn't account
for. Resolved by recomputing both columns directly from `discharge_port`
per ADR 013's region rule, rather than a partial string replace.
Verified after commit: **0 mismatches** between `office_code` and the
`shipment_key` suffix across the full table, and exact row-count
agreement with the discharge-region tally (TUR=3,423, CAN=67,115,
AUS=41,368).

## Schema rename: `core.vendor`/`core.customer` → `core.shipper`/`core.consignee`

A terminology mismatch was raised: `GONDERICI`, `FATURA KESILEN FIRMA
ADI`, and `MUSTERI ADI` don't correspond to standard logistics jargon
(shipper, company-to-be-invoiced, customer respectively), and are
almost always the same real-world entity — but not always. Measured
directly against a real Phase 1 output file: the three columns match
97.9% of the time; the 2.1% divergence is a consistent, repeatable
pattern (a third-party invoicing arrangement), not data-entry noise.
Decision: keep obfuscating the three columns independently rather than
consolidating them, since collapsing them would silently erase a real
business signal.

This surfaced a bigger design question: `core.vendor` is the entity
pool behind all three of those roles, while `core.customer` backs only
`ALICI` (consignee) — a separate id-space entirely. Confirmed
explicitly: "customer" (`MUSTERI ADI`) maps to the shipper pool, **not**
`core.consignee` — an important clarification given how easily
"customer" and "consignee" get used interchangeably in freight
terminology generally.

Renamed for full consistency, executed as a single atomic transaction
after a backup and disposable-container restore test:

- **11 tables**: `core.vendor` → `core.shipper` (+ 4 related tables),
  `core.customer` → `core.consignee` (+ 5 related tables)
- **Every FK column**: `vendor_id`/`customer_id` → `shipper_id`/`consignee_id`
  throughout
- **Every constraint** (~65 total, including auto-generated `NOT NULL`
  constraints) — including legacy inconsistent naming
  (`tbl_vendors_*`, `companies_*`) that predated this project's current
  conventions

Verified independently, post-commit: exact row-count match across all
11 tables (156/155/156/124/156 on the shipper side, 35 × 6 on the
consignee side), zero leftover `vendor`/`customer` references in either
table names or constraint names, and a real end-to-end join confirmed
working through the renamed columns.

## Related design work — not yet implemented

- **Output-stage column rename** for the Phase 1 pipeline
  (`GONDERICI`→`shipper`, `FATURA KESILEN FIRMA ADI`→`company_to_be_invoiced`,
  `MUSTERI ADI`→`customer`, `ALICI`→`consignee`) is designed but not
  yet built. Plan: rename only at the very end of
  `run_phase1_obfuscation.py`, immediately before `write_flat_excel()`,
  leaving every internal pipeline reference (which reads the raw
  Turkish column names) untouched.
- **Role-playing dimension pattern** confirmed for the eventual fact
  table: three foreign keys to `core.shipper` (for the shipper,
  company-to-be-invoiced, and customer roles) and one to
  `core.consignee`. Three companion SQL views over `core.shipper`
  (one per role, with role-specific column aliases) were recommended
  and agreed as the approach, for BI-tool portability — researched and
  confirmed Tableau shares Power BI's single-active-relationship
  limitation, while Metabase and Redash have no equivalent constraint
  since neither maintains a persistent relationship-modeling layer.
  Views not yet created.

## Open items

- [ ] Build the three role-playing views over `core.shipper`.
- [ ] Build the output-stage column rename in `run_phase1_obfuscation.py`.
- [ ] Optional: the fact table itself still needs a name and full
      schema, though its column shape is now effectively determined by
      today's and Phase 1's existing work.
