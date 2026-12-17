# Shipping-Worx Data Platform

Shipping-Worx is a two-phase Python ETL pipeline that transforms inconsistent ERP Excel exports (Air & Ocean shipments) into clean, obfuscated, analytics-ready data — currently landing in PostgreSQL dimension tables, with a fact-table layer and Power BI reporting layer both planned but not yet built.

## 🎯 Objective

- Ingest ERP shipment data (Air & Ocean) from inconsistent Excel exports
- Enforce strict data-quality rules via a conversion-table validation gate
- Apply deterministic obfuscation, anonymizing real company/carrier/staff identities while preserving relationships
- Land validated, obfuscated data in PostgreSQL for reporting and analysis

## 🧠 Core Design Philosophy

### ✅ Fail-Fast, Fix-at-the-Source

> No value enters the database unless it resolves against a known conversion table.

- Obfuscation is the **primary validation gate** — an unmapped value stops the run immediately
- Every correction made in this project's history has been a fix to the source data or a conversion table, followed by a re-run — never a direct edit to output or the database
- Deterministic and repeatable: the same source data always produces the same result

## 🔄 Data Pipeline (as actually built)

```
Excel File (Air / Ocean)
  ↓
Phase 0 — Sweep, parse, reconstruct headers, consolidate
  ↓
Phase 1 — Obfuscate, validate, generate shipment_id, resolve container types
  ↓
🚨 Any unmapped value → hard fail, no partial output
  ↓
PostgreSQL — core.* (dimension tables, active) → fact.* (planned)
```

There is no intermediate database staging step — all transformation happens in Python before anything reaches PostgreSQL.

## 🧱 Data Architecture

### Schemas

| Schema | Status | Purpose |
|--|--|--|
| `core` | Active | Dimension/reference tables — shipper, consignee, carrier, staff, location, cargo status, job type, branch, container type |
| `history` | Active | `shipments_archive` — read-only historical dataset |
| `metadata` | Exists, empty | Kept for a possible future capability (DB-level ETL run tracking) |
| `fact` | Planned | One table per transport mode (`fact.ocean_shipments`, `fact.air_shipments`) — DDL not yet written |

An earlier design (May 2026) also specified `raw`/`stg` staging schemas; they were never populated by the real pipeline and were formally dropped in September 2026 once that was confirmed.

## 🔑 Data Model

### Key identifier: `shipment_id`

The raw business identifiers (`cargo_id`/`position_id`) reset to 1 every year, so neither is safe as a key alone — and empirically, the same `cargo_id` can have multiple `position_id`s. `shipment_id` is a derived 14-digit key (`year(booking_date) × 10¹⁰ + cargo_id × 10⁵ + position_id`), computed in Python during obfuscation rather than by the database, so its generation rule can change without a schema migration. See the Architecture ADRs for the full design and the real edge cases (delayed shipments crossing a year boundary, a narrow residual collision window) that shaped it.

### Relationships

All joins use ID-based fields (`shipper_id`, `consignee_id`, `carrier_code`, `container_type_code`, etc.) — never a display/name field.

## 🔒 Data Governance

### Obfuscation

- Sensitive fields (company names, staff, vessel names, etc.) are replaced via conversion tables — real identities never enter the system
- A conversion table gap is a hard stop, not a silent skip

### Validation

The pipeline stops immediately on:
- A value with no entry in its conversion table
- A missing required column
- An invalid or unparseable date
- (For `shipment_id` specifically) a null year source, or a business identifier reaching its digit ceiling

## 📊 Historical Data

`history.shipments_archive` — read-only, frozen, no constraints or updates; used for reporting and comparison.

## 📂 Repository Structure

```
01_Ingestion/      → File intake (per mode, incoming/processed/failed)
02_Processing/     → All Python (scripts/), conversion tables (obfuscation/), phase outputs, logs
03_Database/       → Schema, views, procedures, validation, indexes
06_Datasets/       → Master conversion-table copies + supporting reference data
07_Documentation/  → Architecture Decision Records (ADRs)
08_Project_Control → Dated project-update notes
99_Archive/        → Superseded/retired files
```

## 📌 Key Architectural Decisions

See [07_Documentation/Architecture/](07_Documentation/Architecture/) — 16+ ADRs as of September 2026. A few worth reading first if you're new to this project:

- **ADR 003** — Type 1 latest-only model for `core.shipments`
- **ADR 007** — the original layered `raw → stg → core → history` design, now marked Superseded once it was confirmed `raw`/`stg` were never actually used
- **ADR 014** — the shipper/consignee terminology rename
- **ADR 016** — `shipment_id`'s full design, revised twice as real edge cases were found; the revision history is as informative as the current state

---

## 📈 Current Status (as of September 2026)

- ✅ Phase 0 (consolidation) and Phase 1 (obfuscation) both fully built and running against real production data, for both Ocean and Air
- ✅ `shipment_id` generation designed, built, and verified in production
- ✅ Container-type resolution (business term → real ISO 6346 code) built and verified in production, including a real business-confirmed imputation rule
- ✅ `core.*` dimension tables populated and in active use
- ✅ Original `raw`/`stg` staging schemas confirmed unused and formally retired
- 🔄 Fact table (`fact.ocean_shipments`/`fact.air_shipments`) — design settled (types, FKs, generated columns), DDL not yet written
- 🔄 Load step (Phase 0/1 output → `fact.*`) — not yet built
- 🔄 Power BI reporting layer — not started

---

## 🚀 Next Steps

- Write and run the `fact.ocean_shipments`/`fact.air_shipments` DDL
- Build the load step, including the collision-safety check documented in ADR 016
- Build out Power BI reporting against the fact tables once populated
