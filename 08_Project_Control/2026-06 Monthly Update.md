# ShippingWorx — June 2026 Project Update

## Status Flag

This is the month the architecture actually changed. Power BI's native M-code layer was retired as the transformation engine and replaced with a Python/SQLite pipeline. The two uploaded weekly files describe a **third, separate design** for this same problem (VSCode-only workflow, PostgreSQL `etl_control` table, `parse_air_v1`/`parse_ocean_v1` parsers). Both are kept apart below rather than merging them, because merging them would misrepresent what's actually running.

---

## Part 1 — What Was Actually Built

### The pivot: PowerBI → Python ETL (22 Jun)

Built a full Python ETL pipeline from scratch to replace Power BI's transformation layer entirely — Power BI's role shrank to visualization only. Constraints driving the design: no Power Automate Desktop license, Windows + Office 365, Python from python.org (not Windows Store), non-technical end user needing a `.bat` double-click or logon-triggered scheduled task.

Established structure:
```
ShippingWorx/
├── Update_Data.bat / Update_Air_Data.bat / install_scheduled_task.bat
├── scripts/  (config.py, pipeline_logger.py, transform_engine.py,
│              air_transform_engine.py, folder_sweeper.py,
│              data_aggregator.py, run_data_aggregator.py)
├── sources/ocean/, sources/air/  (with archive/ subfolders)
├── database/  (SQLite)
├── logs/
├── data/staff/, data/profit/
└── docs/
```
Core rule set at 0.3/0.4/0.1×3 flat: `config.py` as single source of truth, `ModeConfig` dataclass carrying every mode-specific setting through the pipeline so ocean and air share algorithm code without merging state.

### transform_engine.py rebuild and inheritance fixes (25 Jun)

`transform_engine.py` didn't exist in the tracked repo and was rebuilt from scratch. Fixed two inheritance bugs so `AirFileTransformEngine` could correctly override schema constants via `cls.*` rather than frozen module-level constants. Also fixed a `pipeline_logger.py` filename-collision bug (needed seconds + a `mode=` parameter) and a `findstr` limitation in `.bat` path validation caused by backslash-as-escape-character. Renaming `run_data_aggregator.py` → `run_ocean_aggregator.py` was discussed and **explicitly deferred** — still open.

### Schema validation: split-header regression (2 Jul)

The ERP changed its ocean export template mid-stream — headers now split across two rows in a way the existing `_build_stitched_headers` scoring logic didn't catch, because upper-row prefix fragments (`OPERASYON`, `PAZARLAMA`) don't independently score high enough against known headers. Fixed by extending `HEADER_ALIAS_MAP` with `(normalised_text, occurrence_number)` tuple keys to disambiguate duplicate suffixes like `"TEMSILCISI ADI"` appearing twice with different canonical meanings. Deliberately kept in a single dict, per explicit instruction, rather than splitting into a second map.

### Float-parsing corruption bug (2 Jul) — the important one

`_parse_turkish_float()` was unconditionally stripping dots from numeric strings, on the assumption every value was Turkish-formatted text. But native Excel numeric cells produce `str(float)` output that already uses a dot as the decimal point and never contains a comma. Result: `"0.5"` → `"05"` → `5.0`, `"0.84"` → `"084"` → `84.0` — container counts silently inflated by inconsistent factors depending on decimal-digit count. This is the same failure family as May's Power Query bug, but inverted: May was "not applying the fix," July was "applying the fix to values that didn't need it."

Fixed with a conditional `_parse_numeric_cell()` — strips dots **only when a comma is present**, since comma-presence is the one reliable signal that a value is genuine Turkish text rather than a native numeric cell. Deduplicated the logic so `data_aggregator.py` calls the same static method instead of maintaining a diverging copy.

### File structure corruption + dayfirst date bug (3 Jul)

Two stacked bugs found together:
1. `data_aggregator.py` and `transform_engine.py` had been accidentally moved into `scripts/archived_do_not_use/`, and `transform_engine.py` had been misnamed `transform_ending_ocean.py` — pipeline couldn't run at all.
2. `dayfirst=True` in `pd.to_datetime()` was silently corrupting ISO-format ocean dates (`"2026-04-12"` → parsed as December 4th, or `NaT` when the swap was invalid) — 835 of 1,397 rows vanished from the pivot.

Fixed with a per-class `DATE_DAYFIRST` attribute: `False` for ocean (genuinely unambiguous ISO), `True` for air (genuinely ambiguous Turkish `DD/MM/YYYY`). Verified against all 144,559 ocean date cells and all 904 air date cells across the full real file set. Ocean pivot output for Jan–May then matched the known-correct reference numbers exactly.

### Git history reconciliation (3 Jul)

Discovered the tracked `run_data_aggregator.py` in git was actually a mislabeled sandbox test script writing to Excel, not SQLite — the real production writer had never been committed. Structured a five-commit sequence bringing the repo in line with what's actually running: (1) infrastructure catch-up, (2) core pipeline as one atomic rebuild, (3) drop obsolete test scripts, (4) stop tracking reference CSVs, (5) add `.bat` files. Also caught: a logger-name mismatch that had been sending all validation failures to a handleless logger, and business filter rules in `config.py` that were defined but never wired into any code path.

### SQLite/ODBC infrastructure (3 Jul)

Resolved a multi-stage ODBC failure chain for the Power BI connection: wrong bitness of `odbcad32.exe` → path resolution failure on Turkish characters (`Ş`, `İ`) in the OneDrive folder name → wrong driver (`sqliteodbcu.dll`, SQLite 2.x, instead of `sqlite3odbc.dll`, SQLite 3.x) → DSN Database Name field re-pointed at the Turkish-character path during recreation. Final fix: `mklink /D` symlink at an ASCII-only path, DSN pointed at the symlink. This must be recreated if the machine is reimaged.

### DAX scoring model — two sessions (2 Jul)

Built the maritime consignee workload score in Power BI, converging on: flat container block (0.3, presence-only, doesn't scale with volume), normalized ShipKey count × 0.4 (log-normalized, floor 0.05, zero-value exception returning exactly 0), and three binary flags × 0.1 each (vendor complexity, direct carrier, additional workload). A modeling error was caught and corrected mid-session — 0.3 base and 0.3 container multiplier were briefly treated as separately additive, which would have pushed the max to 1.30 instead of 1.0. Binary flags moved from Boolean to 1/0 integer columns in `Dim_Alici` specifically to avoid DAX `MAX()` type errors. `ALLSELECTED` used throughout to respect the Calendar slicer while still expanding `ALICI` context for min/max.


## Part 2 — The Parallel Design Track (from files, not reflected in the shipped system)

**Week 01 — Environment and Ingestion Control**
Specifies VSCode as the *only* approved development tool, GitHub Copilot for AI assistance, and a PostgreSQL `etl_control` table for ingestion tracking (`file_name` PK, `processed` boolean, `row_count`, `status`). Defines file-naming rules for ocean (`DDMMYYYY_HHMM_random.xlsx`) and air (MES file takes priority over GUID file when both exist).  

**Week 02 — Excel Cleaning and Canonical Mapping**
Describes header reconstruction (multi-row header merging) and canonical column mapping via an external `Ocean-Air Columns.csv`, feeding a "validation gate" with hard fail-fast rules (unmapped values, missing IDs, invalid dates, duplicate business keys) — explicitly: *"Obfuscation DOES NOT COMPLETE unless everything is valid."* Also specifies a five-layer schema (`raw.*` / `stg.*` / `core.*` / `history.*` / `metadata.*`).

This is conceptually close to what is accomplished going forward (header stitching in `_build_stitched_headers`, `HEADER_ALIAS_MAP`), but the real implementation is looser than what's written here: the actual pipeline does *not* fail hard on every anomaly — `PipelineValidationError` stops the whole run on schema mismatch, but `folder_sweeper.py` explicitly catches non-validation errors per-file and continues, and optional columns are allowed to be missing (filled null, warning only, not a hard stop). If the fail-fast-on-everything design in this file was meant to be the actual policy, it's currently **not** what's running — worth a direct decision on which behavior is wanted, since right now the code is more permissive than the design doc.
