# 2026-09-30 — Project Update

## What shipped today

**Phase 1 (ADR 015) is now complete for both modes.** `fact.air_shipments`
went live — the Air counterpart to yesterday's Ocean fact tables. Unlike
Ocean, Air needed no FCL/LCL-style split: one row per `shipment_id`,
since Air has no container-split concept anywhere in the source data.

- Design settled in `claude/fact-air-shipments-design-draft.md`,
  including a resolved gap: the source ERP carries no weight or
  piece-count field for air shipments in this pipeline. Confirmed with
  Tolga rather than assumed — `gross_weight_kg`/`piece_count` exist on
  the table but load as NULL for now, kept for a future decoy-fill
  pass without needing a schema migration later.
- DDL committed (`8e1936e`), applied by hand in pgAdmin (`tolga` lacks
  CREATE on schema `fact`, same as the Ocean DDL), verified
  structurally against the live DB immediately after.
- `run_phase02_air_load.py` (`ede4536`) — single load script, no split
  step. Dry-run tested before the table existed, then a real dry run
  and the first real load (run_id 8) after the DDL and grants landed.
- First load independently verified against the live DB: 28 rows, 28
  distinct `shipment_id`s, correct freshness timestamp, all
  `gross_weight_kg` NULL as designed, `metadata.etl_files`/`etl_runs`
  logged.

Commits: `8e1936e`, `ede4536`.

## Still open

- `mcp_reader` has no SELECT grant on either Ocean fact table, despite
  the schema file's header comment implying it does — surfaced while
  granting `air_shipments`. `air_shipments` itself is granted
  correctly to both `tolga` and `mcp_reader`. Backfilling the two
  Ocean tables is a decision, not yet made.
- `tolga` still lacks CREATE on schema `fact` — this is the second
  time a fact-table DDL change needed a manual pgAdmin detour (first:
  the Ocean tracked-DDL gap on 2026-09-29). Worth deciding whether
  that stays deliberate policy or a narrow grant is due.
- Next phase per ADR 015: Phase 2, Power BI dashboards — not started.
