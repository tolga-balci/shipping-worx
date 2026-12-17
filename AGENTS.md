# Shipping-Worx AI Agent Instructions

## 🎯 Project Overview

**Shipping-Worx** is a two-phase Python ETL pipeline that transforms inconsistent ERP Excel exports (Air & Ocean shipments) into clean, obfuscated, analytics-ready datasets stored in PostgreSQL, feeding an eventual Power BI reporting layer.

**Core Design Philosophy: Fail-Fast, Re-Run to Fix**
- ✅ **No value enters the database unless it resolves against a known conversion table**
- Obfuscation is the **primary validation gate** — an unmapped value hard-fails the run
- Corrections are always made at the **source** (a conversion table, or the raw data) followed by a **re-run** — this pipeline has never hand-edited a database value directly
- Deterministic, repeatable, fully auditable — re-running Phase 0/Phase 1 against the same source data always produces the same result

**Data Flow (current, as actually built):**
```
Excel File (01_Ingestion/Raw/{ocean,air}/incoming/)
  → Phase 0: sweep + parse + header reconstruction + consolidate
    (run_phase00_ocean_consolidation.py / run_phase00_air_consolidation.py)
  → flat Excel output (02_Processing/phase0_output/)
  → Phase 1: obfuscate + validate + generate shipment_id + resolve container_type
    (run_phase01_ocean_obfuscation.py / run_phase01_air_obfuscation.py)
  → flat Excel output (02_Processing/phase1_output/)
  → [load step — NOT YET BUILT] → fact.ocean_shipments / fact.air_shipments (PostgreSQL, planned, DDL not yet written)
```

There is no "raw"/"stg" database staging layer — those schemas existed in the original May 2026 design (ADR 007/009) but were never actually populated by the real pipeline, since all transformation happens in Python before anything reaches PostgreSQL. Both schemas were formally dropped 2026-09-16 (see ADR 007's Superseded note). `core.*` (dimension/reference tables — shipper, consignee, carrier, staff, location, cargo_status, job_type, branch, container_type, etc.) is real, populated, and actively used. `metadata.*` exists but is currently empty, kept as a possible future capability.

See [README.md](README.md) for the human-facing overview and [07_Documentation/Architecture/](07_Documentation/Architecture/) for the full ADR history (16 ADRs as of 2026-09-16).

---

## 🔧 Technologies & Key Tools

| Category | Tool | Notes |
|----------|------|-------|
| **Languages** | Python 3, SQL | Phase 0/1 in Python; database in PostgreSQL |
| **Data Processing** | pandas, numpy | numpy added 2026-09-16 for container-count rounding |
| **Excel** | openpyxl | Reading and writing `.xlsx`; explicit cell number-formatting used for `shipment_id` (see Pitfalls) |
| **Database** | PostgreSQL | Database name `shipping_worx` |
| **Analytics** | Power BI | Reporting layer — not yet built against this pipeline's output |

---

## 🚀 Essential Run Commands

Run from `02_Processing/scripts/`:

```bash
# Phase 0 — consolidation (per mode)
python run_phase00_ocean_consolidation.py
python run_phase00_air_consolidation.py

# Phase 1 — obfuscation (per mode; requires that mode's Phase 0 output to exist first)
python run_phase01_ocean_obfuscation.py
python run_phase01_air_obfuscation.py
```

Each run writes its own timestamped log to `02_Processing/logs/`, and any hard-fail or warning is also recorded to `02_Processing/logs/pipeline-error-log.csv`.

---

## 🏗️ Architecture & Components

### Phase 0 — Consolidation (`02_Processing/scripts/`)

- **`folder_sweeper.py`** — sweeps every `.xls`/`.xlsx` file in the source folder, wraps each in the appropriate transform engine, returns a staged manifest with per-file error tracking (`HasError`, `ErrorMessage`). Full resweep every run — not an incremental daily append.
- **`transform_engine.py`** (Ocean) / **`transform_engine_air.py`** (Air) — parses one file: multi-row Turkish header reconstruction (Ocean only — Air's header sits at row 0, no stitching needed), Excel date resolution, schema validation (hard-fails via `PipelineValidationError` on missing/unexpected columns), Turkish character normalization for header matching.
- **`data_aggregator.py`** (`DataAggregatorAndDeduplicator`) — concatenates all staged files, extracts `FileDateTime` from the filename (`DDMMYYYYHHMM_suffix`, Air adds a fixed `_MES` suffix), deduplicates (latest file wins for a repeated business key), enforces types, appends `office_code` as an empty placeholder column for Phase 1 to fill later.
- Ocean-specific: `container_type_gate.py` hard-fails Phase 0 and Phase 1 on a positive container count with no `container_type`, except the closed list in `config.CONTAINER_TYPE_KNOWN_EXCEPTIONS`, which only warns (ADR 019).

### Phase 1 — Obfuscation (`obfuscation_engine.py`)

Zero business logic lives in the runners themselves — `run_phase01_ocean_obfuscation.py`/`run_phase01_air_obfuscation.py` only find the latest Phase 0 file, iterate a registered step list, and write the result.

- **`OBFUSCATION_STEPS`** (Ocean) / **`AIR_OBFUSCATION_STEPS`** (Air) — ordered lists of `(tag, function)` pairs. Each function loads a `ConversionTable-*.csv` from `02_Processing/obfuscation/`, replaces raw values with obfuscated/resolved ones, and **hard-fails** (`ObfuscationValidationError`) if any value has no entry in its table.
- **`apply_container_type_obfuscation()`** (Ocean only, in `OBFUSCATION_STEPS`) — resolves `KONTEYNER TIPI` (a plain business term: `HIGH CUBE`/`DRY VAN`/`REEFER`/`STANDARD`) to a real ISO 6346 code, based on a size bucket computed from the raw container counts. A confirmed business rule (2026-09-16) imputes `count = 1` for a row that has a `container_type` but a genuinely zero container count — a real, permanent mutation of the stored count, not just an internal classification aid.
- **`apply_output_stage_rename()`** (Ocean) / **`apply_air_output_stage_rename()`** (Air) — the deliberate last step, called explicitly rather than looped: renames every column from its raw Turkish name to its final English name (per `ConversionTable-ERPOceanColumnNames.csv`/`ConversionTable-ERPAirColumnNames.csv`), and drops anything mapped to `DROP`.
- **`generate_shipment_id()`** (shared, Ocean+Air) — called explicitly, **after** the output-stage rename (needs `cargo_id`/`position_id`/`booking_date` by their final names). See ADR 016 for the full design: `shipment_id = year * 10^10 + cargo_id * 10^5 + position_id`, `BIGINT`, computed in Python (not a database `GENERATED` column, deliberately, to decouple the rule from schema DDL), year sourced from `booking_date` (the renamed `ACILIS_TARIHI` — **not** sail/departure date, which was tried first and rejected after a real cross-year collision risk was found). Hard-fails on a null year source or on `cargo_id`/`position_id` reaching a 6-digit ceiling.

### Database Schema

| Schema | Status | Purpose |
|--------|--------|---------|
| `core` | Active, populated | Dimension/reference tables — `shipper`, `consignee`, `carrier`, `staff`, `location`, `cargo_status`, `job_type`, `branch`, `operations_group`, `container_type` |
| `history` | Active | `shipments_archive` — read-only, frozen, no `cargo_status`-related columns |
| `metadata` | Exists, empty | Kept 2026-09-16 as a possible future capability (DB-level ETL run tracking); not currently used |
| `raw` / `stg` | **Dropped 2026-09-16** | Never populated by the real pipeline; see ADR 007 |
| `fact` | **Planned, not yet built** | `fact.ocean_shipments` / `fact.air_shipments` — one table per transport mode, `shipment_id BIGINT` as the real key (`UNIQUE NOT NULL`, not `PRIMARY KEY` via `GENERATED`), real FK constraints to every `core.*` table (deliberately enforced at the database level, not just in Python — see ADR discussion around 2026-09-16), `office_code`/`bi_operations_group_code` as `GENERATED ALWAYS AS ... STORED` columns |

**Critical rule, unchanged from the original design:** always use ID-based joins (`shipper_id`, `consignee_id`, `carrier_code`, etc.), never join on a display/name field.

---

## ⚙️ Critical Conventions & Patterns

| Pattern | Detail |
|---------|--------|
| **Turkish normalization** | Raw source columns are in Turkish; header matching normalizes İ→I, Ç→C, Ş→S etc. |
| **File naming** | `DDMMYYYYHHMM_hexsuffix.xlsx` (Ocean); Air adds a fixed `_MES` suffix. Parsed by `extract_file_datetime()` in `data_aggregator.py`. |
| **Fail-fast, re-run to fix** | Every hard-fail is resolved by fixing the source (conversion table or data) and re-running — never a direct database edit. This has held for every correction in this project's history. |
| **Conversion tables** | Live in `02_Processing/obfuscation/`, with a master copy mirrored in `06_Datasets/Company Data/` — both must be kept in sync (an actual drift was found and fixed 2026-09-07). Format: `;`-delimited CSV, `raw_value;resolved_value`. |
| **Comma-decimal CSV exports** | When Tolga exports a `.xlsx` to CSV for review, fractional numeric columns (e.g. container counts) use Turkish-locale comma decimals (`"0,33"`). Any ad-hoc script reading such a CSV must pass `decimal=','` to `pd.read_csv()` — a real verification bug was traced to this on 2026-09-16. |
| **Two-digit phase numbering** | Scripts are `run_phase00_*`/`run_phase01_*` (not `phase0_`/`phase1_`), renamed 2026-09-10 so alphabetical sort stays correct once double-digit phases exist. |
| **Output filenames** | Phase 0: `{Ocean|Air}-YYYYMMDD.xlsx` (overwrites same-day reruns). Phase 1: `{Ocean|Air}-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx` (every run gets its own file, no overwrite). |

---

## 📂 Directory Structure (current)

```
Shipping-Worx/
├── 01_Ingestion/Raw/{ocean,air}/{incoming,processed,failed}/
├── 02_Processing/
│   ├── scripts/            # All Python: config.py, obfuscation_engine.py,
│   │                        #   data_aggregator.py, folder_sweeper.py,
│   │                        #   transform_engine.py, transform_engine_air.py,
│   │                        #   pipeline_logger.py, run_phase00_*.py, run_phase01_*.py
│   ├── obfuscation/         # ConversionTable-*.csv (working copies)
│   ├── phase0_output/       # Phase 0 output
│   ├── phase1_output/       # Phase 1 output (one file per run, not per day)
│   └── logs/                 # Per-run logs + pipeline-error-log.csv
├── 03_Database/
│   ├── Schema/ Views/ Procedures/ Validation/ Indexes/ Functions/ Exploration/
├── 06_Datasets/
│   ├── Company Data/         # Master conversion-table copies (kept in sync with 02_Processing/obfuscation/)
│   └── Source Files/         # Reference data, e.g. ISO Container Types and Sizes.csv
├── 07_Documentation/Architecture/   # ADR 001–016+
├── 08_Project_Control/               # Dated project-update notes
└── 99_Archive/                       # Superseded/retired files (created 2026-09-07; no delete capability, so retired files land here)
```

---

## 🛠️ Common Development Tasks

### Add a new obfuscation/resolution step
1. Add the raw→resolved conversion table to `02_Processing/obfuscation/` (and mirror it in `06_Datasets/Company Data/`).
2. Add the corresponding file/column constants to `config.py`.
3. Write the step function in `obfuscation_engine.py` — load the table, replace the value(s), hard-fail (`ObfuscationValidationError`) on anything unmapped, matching every existing step's shape.
4. Register it in `OBFUSCATION_STEPS`/`AIR_OBFUSCATION_STEPS` (or call it explicitly from the runner if it must run after the rename, like `generate_shipment_id()`).
5. Test against a real Phase 0 output file before considering it done — this project consistently verifies against real data, not synthetic samples.

### Investigate a hard-fail
1. Check `02_Processing/logs/pipeline-error-log.csv` for the failing column/step and the specific unmapped value(s).
2. Fix the conversion table (both copies) or the source data.
3. Re-run Phase 0 and/or Phase 1 — never hand-edit output or the database directly.

### Trace a shipment end-to-end
1. Start with `cargo_id`/`position_id` (the business identity — resets yearly, not safe alone as a key).
2. `shipment_id` is derived from `year(booking_date) * 10^10 + cargo_id * 10^5 + position_id` — recomputable and independently verifiable from the retained source columns.
3. Follow into Phase 1 output, then (once built) `fact.ocean_shipments`/`fact.air_shipments`.

---

## 📖 Documentation & References

- [07_Documentation/Architecture/](07_Documentation/Architecture/) — all 16+ ADRs. Particularly relevant: **ADR 003** (Type 1 latest-only model), **ADR 007** (layered architecture, now Superseded), **ADR 014** (shipper/consignee rename), **ADR 015** (Phase 0/1 numbering explained), **ADR 016** (`shipment_id` design, revised twice — read its full revision history, not just the latest section).
- [08_Project_Control/](08_Project_Control/) — dated project-update notes; the most reliable record of what actually happened and why, session by session.
- [README.md](README.md) — human-facing project overview.

---

## ⚠️ Common Pitfalls & How to Avoid

| Issue | Cause | Solution |
|-------|-------|----------|
| Obfuscation hard-fail | A raw value has no entry in its conversion table | Fix the table (both copies), re-run — never hand-edit output |
| `shipment_id` collision | Two different real shipments compute the same key (narrow residual risk right at a Dec 30–31 year-boundary) | See ADR 016's Collision resolution mechanism — a human-reviewed year-override table, not an automatic fix |
| A CSV export shows `2.026E+13` for `shipment_id` | Excel's default "General" cell format switches to scientific notation for long integers | Already fixed 2026-09-10 — both `write_flat_excel()` functions explicitly force `number_format = "0"` on that column |
| Ad-hoc verification script shows a wrong row count against container counts | Reading a comma-decimal CSV export without `decimal=','` | Pass `decimal=','` when re-reading a Tolga-exported CSV for verification |
| A file/schema seems to be missing | `raw`/`stg` schemas and several old-named scripts/files were deliberately retired | Check `99_Archive/` and the relevant ADR before assuming something broke |

---

## 🔗 Database Connection

- Database: `shipping_worx` (PostgreSQL)
- Query via the `postgres` MCP tool (read-only) in this environment; DDL/DML is always presented to Tolga to run himself via `psql`, never executed directly — this project has a consistent pattern of independent post-commit verification rather than direct writes from the assistant.

---

## 💡 For Your Next Task

1. Check `08_Project_Control/` for the most recent dated update before assuming you know the current state.
2. This pipeline is two-phase (Phase 0 consolidation, Phase 1 obfuscation) — there is no Phase 2/load step yet; the fact table DDL itself hasn't been written as of 2026-09-16.
3. Every correction is source-fix-and-re-run. Never edit a database value or output file directly.
4. Read the relevant ADR before touching a foundational design (`shipment_id`, the layered schema, the shipper/consignee rename) — several were revised after real edge cases were found, and the revision history matters as much as the current state.
5. Verify against real data before declaring anything done — this project's whole discipline rests on that.

---

*Last updated: 2026-09-18*
