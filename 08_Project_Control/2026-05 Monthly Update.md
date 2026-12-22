# ShippingWorx — May 2026 Project Update

## Status Flag

Two unconnected efforts ran in parallel this month, and neither is the system running today:

| Track | What it was | Where it went |
|---|---|---|
| **Production** | Power BI Power Query M — native ingestion, no Python involved yet | Superseded in June by the Python/SQLite pipeline |
| **Learning/portfolio** | PostgreSQL raw → staging exercise (`raw_shipments_full`, `staging_shipments`) using anonymized 2025 data | PostgreSQL is not implemented yet, working on SQLite for prototyping.|

The `shipping_worx.db` / `transform_engine.py` architecture doesn't exist yet at this point in the timeline — it's June's progress.


## Production Work (from chats)

### Power BI decimal conversion — Turkish locale bug (11 Jun)

Container quantity columns (`20 KONTEYNER ADEDI`, `40 KONTEYNER ADEDI`, `TEU`) were losing or corrupting decimal values under `tr-TR` locale (comma decimal separator). This was diagnosed and fixed entirely inside Power Query M, across a three-stage chain: `Fn_TransformFile_Deniz` → `Deniz_Staging_Raw` → `Deniz_Staging`.

**Root causes found (two, stacked):**

| # | Cause | Fix |
|---|---|---|
| 1 | `Number.FromText` in `Fn_TransformFile_Deniz` replaced commas with dots, then parsed under `tr-TR` context — where dots are thousands separators — turning `3,25` into `325` | Added `"en-US"` as the explicit locale argument to `Number.FromText` |
| 2 | `Deniz_Staging`'s `#"Set columns to text and whole number"` step applied `Int64.Type` to the three container columns, rounding `0.50`→`0` and `1.50`→`2` | Changed those three columns to `type number` |

A secondary defect was also caught: `#"Filtered Rows1"` contained a hardcoded diagnostic filename filter that was blanking the entire production table. Removed, and the pipeline reconnected directly to `#"Expanded Table Column1"`.

This is the direct conceptual predecessor of the July `_parse_numeric_cell()` bug (unconditional dot-stripping) fixed later in Python — same underlying problem (Turkish comma-vs-dot ambiguity), different engine, same failure mode: numbers that already look Turkish get double-processed or truncated.

### Power BI incremental refresh caching (11 Jun)

Investigated whether Power BI could avoid re-reading all source files on every refresh. Covered:
- Power BI's Incremental Refresh partitioning model, `RangeStart`/`RangeEnd` reserved parameters
- Two filtering strategies for flat files: filter by an in-file date column vs. filter by file `Date Modified` metadata
- Key limitation: flat file sources don't support query folding, so even with incremental refresh, the *active* refresh window still scans all source files — only historical partitions are actually protected
- Next step: file-metadata filtering for small datasets; staging into PostgreSQL for query folding.


## Parallel Learning Track 

**Dataset Understanding + SQL Basics**
- Defined data grain: `Purchase Order Number + Item Number + Shipment Key (+ Container ID when present)` — one row per that composite key
- Core entities mapped: Purchase Order, Booking, Shipment, Container, Vendor, Carrier, Lane
- PostgreSQL 18 stood up with `LOCALE_PROVIDER=icu ICU_LOCALE='tr'` — a genuine attempt to solve the Turkish-locale problem *at the database layer* rather than in transformation code
- Raw table `tmp_shippingdata_sql` created with ~65 explicit columns, loaded via `COPY ... CSV HEADER`
- Exploration queries run: row counts, distinct shipment counts, shipment mode breakdown, booked-vs-shipped variance, global lane exposure

**Full Dataset Load + Schema Alignment**
- Escalated to a full-column raw table (`raw_shipments_full`, all TEXT, zero data loss on ingest) and a typed staging table (`staging_shipments`, numeric casts applied)
- Explicit design principle recorded: **never transform during ingestion — always keep a raw, intact copy first.** This is the same principle the July chats independently re-derive for the Python pipeline (`FolderSweeper` stages files before `data_aggregator.py` touches them), just arrived at earlier, in a different stack.
