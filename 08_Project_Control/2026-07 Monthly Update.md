---
title: Monthly Update
date: 2026-07-31
tags: [shipping-worx, monthly-summary, phase-0, phase-1, core-carrier, docker, postgresql]
aliases: [2026-07-monthly-update]
status: reference
source: synthesized from daily project updates (2026-07-16 through 2026-07-30)
related: [[2026-06 Monthly Update]], [[2026-08 Monthly Update]]
---

# ShippingWorx — July 2026 Project Update

## Status Flag

The month Phase 0 (data consolidation) was finished for both transport
modes and Phase 1 (obfuscation) began in earnest — the port/location/
routing layer, KARSI POZISYON NO, and MB/L NO were all designed and
built by month's end. Infrastructure work (Docker/pgAdmin backup-restore,
directory restructuring, ADR cleanup) and the first version of
`core.carrier` were also completed this month, ahead of the pipeline
work that would depend on them.

---

## Part 1 — What Was Actually Built

### Docker Compose + MCP server wiring, backup/restore verified (16 Jul)

Got `crystaldba/postgres-mcp` running via Docker Compose with credentials
pulled from a dedicated `.env` file rather than hardcoded or mixed with
`.bash_secrets`'s incompatible `export KEY=val` shell syntax — `env_file:`
and shell interpolation don't mix, and this was the original failure's
root cause. Claude Desktop wired to invoke the service directly via
`docker compose run --rm -T postgres-mcp` (`-T` required to avoid a TTY
corrupting the MCP stdio transport).

Established and fully verified a backup/restore procedure for the
PostgreSQL 18 `shipping_worx` database: roles need a separate globals
backup (pgAdmin's Backup Globals, restored before the database dump, not
with it); pgAdmin's Query Tool can't run PostgreSQL 17+'s
`\restrict`/`\unrestrict` meta-commands, so globals must go through the
container's actual `psql` binary instead. Verified end-to-end against a
disposable Docker container: 3 roles, 6 schemas, and an exact row-count
match (111,906) on `history.shipments_archive` confirmed data integrity
through the full cycle.

### Phase 0 — ocean and air consolidation, both completed (16–17 Jul)

Built `run_phase0_ocean_consolidation.py`, reusing `transform_engine.py`,
`data_aggregator.py`, and `folder_sweeper.py`. Fixed a `config.py` path
model that couldn't correctly serve both `02_Processing/` internals and
the top-level numbered folders with one anchor — split into
`PROCESSING_DIR`/`ROOT_DIR`. Fixed a silent `pipeline_logger.py` bug
truncating hyphenated run modes (`"ocean-phase0"` → `"ocean"`) by storing
the mode string verbatim instead of re-parsing it from the renamed log
file. Verified: 71 source files → 1,397 deduplicated rows, correct
typing, `office_code` empty throughout as intended (population
deliberately deferred to Phase 1).

Built `run_phase0_air_consolidation.py` the next day, mirroring the ocean
runner. A new intra-file duplicate-key guard, added to catch a different
class of problem, immediately surfaced a real bug: `AIR_DEDUP_KEY` was
inherited unchanged from the prior project as `"MAWB NO"` — but a real
Master Air Waybill legitimately consolidates multiple distinct shipments,
so this key was silently discarding two of every three such rows with no
error. Fixed by switching to `"YUK NO"`, the same identifier ocean uses.
Verified: 41 files → 13 unique shipments, zero duplicate-guard warnings
after the fix.

### Legacy cleanup and archive index finalization (17 Jul)

Removed every remaining trace of the unrelated prior project the
codebase was inherited from: SQLite constants and the the legacy SQLite file
path (this project's database is PostgreSQL only), the legacy project prefix naming
renamed to `ShippingWorx_*`, stale docstring references to retired
scripts. Output naming changed from Turkish-branded filenames to
`Ocean`/`Air`, ahead of obfuscation.

Ran the `history.shipments_archive` index cardinality query for real
against production (not a sample) and corrected a wrong claim from an
earlier session: `feeder_load_port` and `mother_carrier_name` had been
judged "low-cardinality by nature" from a 200-row sample showing 2 ports
and 4 carriers; the real numbers (25 and 38) are an order of magnitude
higher and qualify as legitimate composite-index leading columns by the
same selectivity math already applied to `customer_id`/`vendor_id`. Final
DDL — 3 composite covering indexes, 4 index drops, a `CLUSTER`, and a
`VACUUM (FREEZE, ANALYZE)` — executed and verified directly against the
live database the same day.

### Directory restructuring and ADR cleanup (19 Jul)

Decoupled live ingestion from `06_Datasets` (an ADR_010 reference/
controlled-data folder that had been doing double duty) into a proper
`01_Ingestion/Raw/{ocean,air}/{incoming,processed,failed}` structure —
`incoming/` stays a symlink to the external source project, `processed/`/
`failed/` are real local folders, copy-based so the shared symlinked
folder is never mutated. A file-mover model was agreed (corrupt files to
`failed/` immediately; success moves to `processed/` only after DB
confirmation, not just successful parsing; schema validation failures
stay in `incoming/` to force a manual fix) but not yet built. Phase 0
output relocated from `06_Datasets/` to `02_Processing/phase0_output/`,
matching its actual role as a mid-pipeline artifact.

`.gitignore` audited: two real gaps closed (`phase0_output/`, and a
case-sensitivity bug on the `Obfuscation` folder name). Six ADRs
corrected for stale internal numbering and two real bugs in ADR_012's
reference SQL (`h.company_id` → `h.customer_id`; a same-table typo in a
join condition). `core.customers`/`core.vendors` references corrected to
the actual singular schema names throughout.

### `core.carrier` built (19 Jul)

The dimension table resolving carrier identity across
`history.shipments_archive` and new source data. Natural key
`carrier_code` (renamed from `mother_carrier_code`, since the column
holds feeder, mother-vessel, and airline codes, not just one). SCAC
codes for ocean/forwarders, IATA AWB prefixes for air, `is_canonical`
added to resolve carriers with multiple historical codes to one ETL
target per mode — determined empirically from real mode-usage counts,
not assumed. DSV deliberately given no canonical air code, since zero
air history exists for DSV under any code — an unprecedented DSV/air
row will correctly hard-fail for manual review rather than silently
guessing. Final table: 52 rows.

### Vendor data prep for 32 new vendors (20 Jul)

Filled location, load-port, and terminal-function-code data in Excel for
32 new vendor rows ahead of manual database upload. A data anomaly
(`vendor_id` 30004 — doesn't exist, doesn't fit the table's ID pattern)
was flagged for review rather than guessed at, and confirmed as a typo
for 3004 (Milas). Correct `port_id` (330) was sourced directly from the
database rather than any workbook lookup table.

### Transshipment/port data-quality audit (28 Jul)

Confirmed `ConversionTable-PortLoadDischargeTransship.csv` was a complete
match (67/67) against `history.shipments_archive`'s recorded route
history. Gap analysis on locations with vendors/customers but no
shipment history narrowed several apparent gaps down to genuine naming
inconsistencies rather than missing data: `core.location` had "New Ark"
(should be "Newark") and "Shenzen" (should be "Shenzhen"), both
corrected. A transshipment typo ("Pusa" instead of "Pusan," 35 rows) was
corrected in both the conversion table and, as a deliberate ADR_003
exception, in the frozen archive itself.

### Phase 1: discharge port, final destination, and transshipment built (30 Jul)

`apply_discharge_port_obfuscation()` and `apply_final_destination_obfuscation()`
built, mirroring the existing `load_port` step's pattern. Transshipment
required genuinely new infrastructure — a composite-key helper,
`_apply_pair_mapping_to_new_column()`, to look up a `(load_port,
discharge_port)` pair rather than a single key, writing into a brand-new
`TRANSSHIPMENT PORT` column (never renaming `VARIS ULKESI`, kept
untouched per every other step's rule).

Building the transshipment conversion table surfaced a major data-quality
gap: 12 of 23 real transshipment hub names had no `core.location` entry
at all. Real UN/LOCODEs were researched and verified for all 12
(Algeciras, Balboa, Cartagena, Colombo, Jebel Ali, Marsaxlokk, Port
Klang, Busan, Sines, Singapore, Tangier Med, Valencia) before insertion.

The first end-to-end Phase 1 run crashed on a raw `astype(int)` call when
transshipment received un-obfuscated text instead of a resolved port —
traced to a cancelled booking (`HAT ADI = "IPTAL"`) with a null customer
that had reached Phase 1 at all. Fixed the crash properly (coerce with
`pd.to_numeric(errors="coerce")`, raise a clean validation error instead)
and fixed the actual root cause by adding `IPTAL` to the existing
`ROUTE_EXCLUSIONS` filter, alongside `AVATAR`. A second run surfaced 29
genuinely new, unmapped route pairs; while researching hub assignments
for these, a self-caught bug was found — an `INNER JOIN` had silently
dropped one real historical route (Gemlik → Santos → Tangier Med) from an
earlier build of the table, due to a naming mismatch between
`core.location`'s "Tanger Med" and the archive's "Tangier Med." Rebuilt
using a `LEFT JOIN` for verification going forward; the true count of 67
real historical routes was confirmed unchanged. The 28 remaining new
routes were assigned synthetic hubs, deliberately varied across
carrier-alliance geography, since deep per-route research isn't
warranted for obfuscated data. A third run completed cleanly: 1,393 rows
in, 1,393 out, 0 errors — independently re-verified against the
conversion table directly, not just the run log.

## Part 2 — Design Decisions for Next Month

Four new Phase 1 obfuscation targets identified at month's end, not yet
built: `KARSI POZISYON NO`'s three-part rewrite (customer_id prefix,
random direction letter, region-code suffix derived from discharge
country) and `MB/L NO`'s carrier-code-plus-random-digits replacement.

## Open Items Carried Into August

- File-mover logic (copy-to-`processed`/`failed`) — design agreed, not
  built; deferred until the Phase 1 DB-write step is designed alongside
  it.
- `OCEAN_CARRIER_ALIAS_MAP`/`AIR_CARRIER_ALIAS_MAP` — designed, not yet
  added to `config.py`.
- Whether to retroactively correct `mother_carrier_code` in
  `history.shipments_archive` for mode-consistency — open, conflicts
  with the existing FREEZE/CLUSTER optimization if done.
- Fact table design and FK relations back to `core.carrier` — parked
  until obfuscation settles the final table shape.
- `KARSI POZISYON NO`/`MB/L NO` obfuscation — designed, not yet built.
