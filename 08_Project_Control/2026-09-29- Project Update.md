# 2026-09-29 — Project Update

## What shipped today

**Phase 2 (`fact.ocean_fcl_shipments` / `fact.ocean_lcl_shipments`) went live.**
First real load run (run_id 4) succeeded end-to-end: 1868 FCL rows, 215
LCL rows, independently re-verified against the live database. Full
detail — three bugs found and fixed (two by dry run, one only surfaced
by the live `INSERT` itself: a `container_split.py` size-collision bug),
the `NOT NULL` loosening on 9 columns, the `etl_files.file_name` UNIQUE
constraint drop — is tracked in the design doc
(`claude/fact-ocean-fcl-lcl-design-draft.md`), not duplicated here.

Commits: `5873e63`, `cd3fcb3`, `8b9b00e`.

## Backup/restore verification (disaster-recovery drill)

Ran a real restore test, not just a backup-exists check:

1. Spun up a disposable Postgres container (Podman, separate from the
   dev database) purely to restore into — never touched the live
   instance.
2. Restored the most recent globals dump, then the most recent full
   `shipping_worx` database backup via `pg_restore -v`. Zero errors,
   other than one expected/harmless "role postgres already exists"
   notice from the globals restore.
3. Verified structurally: all five non-`public` schemas present
   (`core`, `fact`, `history`, `metadata`, `scratch`), all tables,
   views, sequences, constraints (including both fact tables' FKs and
   the two partial unique indexes on `ocean_lcl_shipments`), and
   indexes restored intact.
4. Verified on data: `fact.ocean_fcl_shipments` = 1868 rows,
   `fact.ocean_lcl_shipments` = 215 rows — an exact match to today's
   live run_id 4 counts.
5. Re-checked those same counts after recreating the container (proving
   the restored data survives a container restart, not just a
   one-off query), then tore the whole test environment down
   (`podman compose down -v`), including the volume — no leftover
   state, no side effects on the real database.

**Result: the backup/restore process is confirmed to work, end to end,**
on today's data — not assumed from the backup job merely completing
without error. This is the first time this pipeline's restore path
(as opposed to just its backup path) has actually been exercised.

## Still open

- No tracked DDL script for the `fact` schema in `03_Database/Schema/`
  (flagged in the design doc's header — not done in this session).
- The freshness-floor safeguard's "reject a stale file" path is still
  unexercised (first load started from empty tables).
- This restore drill was manual/ad hoc — not yet a scheduled or
  automated recurring test.
