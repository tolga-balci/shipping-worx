# ADR 021 - Same-Day Loads And Re-Runs Are Always Allowed

- **Status:** Accepted
- **Date:** 2026-12-17
- **Scope:** `run_phase02_ocean_fcl_lcl_load.py`, `run_phase02_air_load.py`
- **Related:** ADR 003 (Type 1 latest-only model), ADR 020
- **Ticket:** SHWX-00066

## 1. Context

Both loaders refuse a file that is older than what is already loaded, so that an old export picked by mistake cannot overwrite newer data. "Older" was decided by comparing full timestamps. A file stamped 09:00 was therefore refused once a file stamped 18:00 from the same day had been loaded, although running and re-running on the same day is normal operation.

## 2. Decision

The safeguard compares calendar days. For every shipment mode (ocean FCL, ocean LCL, air):

| Newest timestamp in the incoming file, against what is loaded | Result |
|---|---|
| Later day | Load |
| Same day, any time of day | Load |
| Earlier day | Refuse |

The floor is unchanged: the greater of the newest `source_manifest_timestamp` in the fact table and the newest successful `file_datetime` in `metadata.etl_files`. Timestamps are stored without a time zone, so the day is the day as written in the export.

## 3. Consequences

- A load can be repeated on the same day as often as needed.
- Within one day, the last load wins. Loading the morning export after the evening export replaces the evening values with the morning values for the shipments in the file, and the safeguard will not object. Loading the evening export again restores them.
- Protection against files from earlier days is unchanged.

## 4. Verification

`test_load_freshness.py` runs both loaders against a throwaway PostgreSQL cluster: 11 scenarios in each of the three modes. Against the previous loaders the 12 same-day scenarios with an earlier time fail; with this change all 33 pass.
