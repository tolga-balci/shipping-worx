---
title: Phase 0 Major Update
date: 2026-07-16
tags: [shipping-worx, project-update, postgresql, docker, phase-0]
aliases: [2026-07-16-phase-0-major-update]
status: active
source: conversation (2026-07-16)
related: [[PostgreSQL Backup And Restore With pgAdmin And Docker]], [[2026-07-17 Air Phase 0 and Open Threads Closeout]]
---

# Phase 0 Major Update

## Reason

Rolling status check across three recent workstreams: Docker Compose secrets wiring for the postgres-mcp server, the pgAdmin/Docker backup-restore workflow for `shipping_worx`, and Phase 0 (ocean consolidation) progress. No single conversation covers all three — this note consolidates them into one snapshot.

## 1. Docker Compose + `.bash_secrets` wiring (MCP server)

**Goal**: get `crystaldba/postgres-mcp` running via Docker Compose, credentials pulled from secrets rather than hardcoded, then wired into Claude Desktop.

**Resolved**:
- Root cause of the original failure was mixing two incompatible mechanisms — `env_file:` (expects plain `KEY=value`, no `export`, no shell expansion) vs. shell interpolation (`${VAR}` in the compose YAML, sourced from the invoking shell's environment). The `.bash_secrets` file uses `export KEY=val` bash syntax, which only works with the interpolation approach, not `env_file:`.
- Landed on a dedicated `.env` file (Compose auto-loads `.env` in the project directory) as the source of truth, separate from `.bash_secrets`, avoiding the need to source anything manually before `docker compose up`.
- A stray `{DB_PASS}` (missing `$` prefix) was caught via `docker compose config` before it caused a broken `DATABASE_URI` at runtime — worth running `docker compose config` as a standing pre-flight check on any compose file edit.
- Claude Desktop integration invokes the already-configured service directly: `docker compose run --rm -T postgres-mcp`, with `-T` required to suppress TTY allocation (a TTY corrupts MCP's stdio JSON-RPC transport). This keeps `.env` as the single credential source instead of duplicating secrets into `claude_desktop_config.json`.
- Windows path caveat for the `-f` flag in `claude_desktop_config.json`: JSON requires `\\` escaping, or use forward slashes to sidestep it entirely.

**Status**: Working configuration confirmed via standalone `docker compose run` test.

## 2. Backup & restore workflow for `shipping_worx` (pgAdmin + Docker)

**Goal**: establish a verified, repeatable backup/restore procedure for the PostgreSQL 18 `shipping_worx` database (WSL2), tested against a disposable Docker container.

**Key points**:
- Roles/users require a **separate globals backup** (pgAdmin's Backup Globals option) — this is distinct from the per-database dump and is not included in it.
- Restore order matters: **globals first, then the database dump.**
- pgAdmin's Query Tool sends raw SQL only — it does not understand `\restrict`/`\unrestrict`, the psql meta-commands PostgreSQL 17+ started emitting in dump output. Running a globals SQL file through the Query Tool throws a `42601` syntax error on those lines. Fix: run the globals file through the container's actual `psql` binary — `docker exec -i postgresql-db-1 psql -U postgres -f <path>` — not pgAdmin's Query Tool.
- Watch the `-f` flag on that command specifically: omit it and the file path gets parsed as a database name, silently truncated to 63 characters.
- pgAdmin's backup Sections checkboxes (Pre-data / Data / Post-data): checking **Data only** produces a dump with no DDL, which will fail to restore into an empty database. All three are needed for a full restorable backup.

**Verification performed** (against the Docker test container, `postgres:18` on port 5433):
- 3 roles confirmed (`postgres`, `mcp_reader`, `tolga`) via `\du`
- 6 schemas confirmed (`core`, `history`, `metadata`, `public`, `raw`, `stg`) via `\dn`
- Row count on `history.shipments_archive` confirmed at 111,906 — matches source, confirming data integrity through the full backup/restore cycle

**Status**: Full backup/restore/verify cycle completed successfully. Reference note produced separately: *PostgreSQL Backup And Restore With pgAdmin And Docker*.

## 3. Phase 0 — ocean consolidation

**Goal**: produce a flat, consolidated Excel workbook from raw ocean freight source files (Turkish-language `.xls`/`.xlsx`) as the pre-obfuscation review step ahead of Phase 1.

**Work done**:
- Built `run_phase0_ocean_consolidation.py`, reusing the existing `transform_engine.py`, `data_aggregator.py`, and `folder_sweeper.py` components — sweeps ocean source files, applies dedup and business filters, writes one flat workbook with an empty `office_code` column reserved for Phase 1 population.
- `config.py` corrected three times in sequence:
  1. `SOURCE_OCEAN` realigned to the ADR-010 directory structure.
  2. Single `ROOT_DIR` anchor split into `PROCESSING_DIR` (for `02_Processing/` internals — logs, data, docs) and `ROOT_DIR` (for the Shipping-Worx top-level numbered folders) — one anchor couldn't correctly serve both levels.
  3. Stale SQLite constants removed (carryover from a prior project); `PIPELINE_NAME`/`LOGGER_NAME` renamed `ShippingWorx_*`.
- Fixed a silent bug in `pipeline_logger.py`: `close_logging()` was re-deriving the run mode by splitting the pending log filename on `-` and taking index `[1]`, which silently truncated hyphenated modes like `"ocean-phase0"` down to `"ocean"` on file rename. Fixed by storing the mode string verbatim at `configure_logging()` time instead of re-parsing it later.
- Stale docstring references to `run_data_aggregator.py`, `run_air_aggregator.py`, and `transform_engine_air.py` removed from the cleaned scripts.

**Verified output**: 71 source files processed → 1,397 deduplicated rows, correct typing, business filters applied, `YUK NO` uniqueness confirmed, `office_code` empty throughout as intended.

**Status**: Phase 0 ocean consolidation functionally complete and verified. `office_code` population is explicitly deferred to Phase 1 obfuscation — not derived from `OPERASYON SUBE KODU` or any other existing column.

## Open Threads

- [ ] Cardinality query output for `history.shipments_archive` index finalization (customer_id/vendor_id as composite leading columns vs. `INCLUDE`-only) — still pending as of the last archive-indexing session.
- [ ] Fact table design — blocked on dim table finalization, which is now largely complete; can likely start.
- [ ] `transform_engine.py` update for actual Excel input column headers — explicitly deferred, not yet resumed.
- [ ] Phase 0 air consolidation — ocean path is done; air equivalent not yet started.
