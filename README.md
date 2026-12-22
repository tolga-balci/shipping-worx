# Shipping-Worx Data Platform

Shipping-Worx is a Python and PostgreSQL pipeline that turns inconsistent ERP Excel exports of ocean and air freight into validated, obfuscated, analytics-ready data for a Power BI reporting layer.

Progress is tracked in the public [project board](https://github.com/users/tolga-balci/projects/2).

## 🏭 Factory Engineered, Not Vibe-Coded

This is a Factory Engineered project. AI tools are used in the work, inside a defined process where a human owns the design and approves what ships:

- **Decisions are written down first.** Significant design choices are recorded as numbered [Architecture Decision Records](07_Documentation/Architecture/), including the alternatives that were rejected and the revisions made after real edge cases.
- **Quality gates are in the code.** An unmapped value, a schema change in the source or a missing container type stops the run.
- **Changes are verified against real data.** A change is run on a copy of the actual source files before it is accepted.
- **Database changes are reviewed by a human.** Schema and reference-data changes are written as scripts, checked, and run and committed by the project owner.
- **Work is traceable.** Features, defects and open items are tracked as tickets and shown on the project board, including the things that went wrong.

## 🧠 Core Design Philosophy

> No value enters the database unless it resolves against a known conversion table.

- Obfuscation is the **primary validation gate**: an unmapped value stops the run
- Fail fast, fix at the source (the data or a conversion table), re-run
- Deterministic and repeatable, with stable identifiers across runs

## 🔄 Data Pipeline

```
ERP Excel exports (Ocean / Air)
  ↓
Phase 0   Sweep, parse, reconstruct headers, deduplicate, consolidate
  ↓
Phase 1   Validate, obfuscate, resolve container types, generate shipment_id
  ↓         🚨 unmapped value or failed check → hard stop
Phase 2   FCL/LCL split (ocean), load into PostgreSQL fact tables
  ↓
Power BI  Reporting layer (planned)
```

All transformation happens in Python before anything reaches PostgreSQL.

## 🧱 Data Architecture

| Schema | Purpose |
|--|--|
| `core` | Dimension and reference tables: shipper, consignee, carrier, staff, location, cargo status, job type, branch, container type |
| `fact` | Shipment facts: ocean FCL, ocean LCL, air |
| `history` | Read-only historical dataset |
| `metadata` | ETL run tracking |

An earlier design specified `raw` and `stg` staging schemas. They were never populated and were dropped in September 2026 (see ADR 007).

## 🔑 Data Model

The source identifiers `cargo_id` and `position_id` reset every year, so neither is safe as a key. `shipment_id` is a derived 14-digit key:

```
year(booking_date) × 10¹⁰ + cargo_id × 10⁵ + position_id
```

[ADR 016](07_Documentation/Architecture/ADR%20016%20-%20Fact%20Table%20Derived%20Columns.md) covers the design and the edge cases behind it. All joins use ID fields, never display names.

## 🔒 Data Governance

- Company, staff and vessel names, among other fields, are replaced through conversion tables before data reaches the database
- Source files, conversion tables and pipeline outputs are private and not part of this repository, so the pipeline cannot be run from a clone alone
- Publication rules are recorded in [ADR 018](07_Documentation/Architecture/ADR%20018%20-%20Publication%20Rules%20and%20Private%20Business%20Filter%20Table.md)

## 📂 Repository Structure

```
02_Processing/scripts/     Pipeline code and tests
03_Database/Schema/        DDL
03_Database/Procedures/    Onboarding checklist and reference-data scripts
06_Datasets/Source Files/  Public reference data (ISO 6346 container types)
07_Documentation/          Architecture Decision Records, data dictionary
08_Project_Control/        Dated project update notes
09_Portfolio_Output/       Case studies
AGENTS.md                  Technical guide to the codebase
```

## 📌 Where to Start Reading

- [ADR 015](07_Documentation/Architecture/ADR%20015%20-%20Project%20Phase%20Definitions.md): what each phase means
- [ADR 007](07_Documentation/Architecture/ADR%20007%20-%20Layered%20Data%20Architecture.md): the original layered design, and why it was superseded
- [ADR 014](07_Documentation/Architecture/ADR%20014%20-%20Shipper%20Consignee%20Terminology%20and%20Schema%20Rename.md): the shipper/consignee terminology rename
- [ADR 019](07_Documentation/Architecture/ADR%20019%20-%20Hard%20Stop%20On%20Missing%20Container%20Type.md): how a data-quality warning became a hard stop
- [Project update notes](08_Project_Control/): what was done, found and decided, session by session. Names are replaced with generic terms ([ADR 018](07_Documentation/Architecture/ADR%20018%20-%20Publication%20Rules%20and%20Private%20Business%20Filter%20Table.md))

## 📈 Status (December 2026)

- ✅ Phase 0 and Phase 1 complete for ocean and air, running against current production exports
- ✅ Fact tables created; loaders built for ocean (FCL, LCL) and air
- 🔄 Phase 2 hardening before the next full load
- ⏳ Power BI reporting layer
