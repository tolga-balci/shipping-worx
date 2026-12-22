# 2026-12-22 Project Update

Covers the period since the 2026-09-30 note. Third-person; Tolga is the project owner.

## State At A Glance

| Area | State |
|---|---|
| Phase 0 and 1 | Complete for Ocean and Air. Last full run 2026-12-17: ocean 2,524 rows, air 52 rows |
| Phase 2 | Ocean FCL/LCL split, fact tables and both loaders built |
| Fact tables | Hold the September 2026 load: 1,868 FCL rows, 215 LCL rows, 28 air rows. The 2026-12-17 data is not loaded |
| Public repository | `tolga-balci/shipping-worx` on GitHub, public. The Codeberg repository was deleted by Tolga |
| Public board | GitHub project board 2, one issue per ticket |

## What Happened Since 2026-09-30

- **Fact tables and loaders.** `03_Database/Schema/08_fact_schema.sql` created `fact.ocean_fcl_shipments`, `fact.ocean_lcl_shipments` and `fact.air_shipments`. `metadata.etl_runs` shows nine load attempts: three failed ocean attempts before the first success (run 4), then air attempts that failed on a missing table and a missing privilege before the dry run (run 7) and the load (run 8). Run 9 is the 2026-12-17 air dry run, which passed (28 deletes, 52 inserts, nothing committed).
- **Ocean container type (SHWX-00069 closeout).** ADR 019: a positive container count with no `container_type` stops Phase 0 and Phase 1, except a closed list of known exceptions. Cargo 7526, 7527 and 7528 (2026) were removed from the export by hand after the Phase 0 run and are still in the LCL fact table as LCL rows with count 0. No action was decided for them. Tolga asked to be reminded if they turn up again.
- **Conversion tables.** Five shippers, three vessels and two routes were added to both copies on 2026-12-17.
- **Publication.** The repository was published to GitHub with a parentless baseline commit, then switched to public. Publication rules are in ADR 018. `AGENTS.md` is never committed or pushed.
- **Tickets.** All 89 imported tickets were renumbered to `SHWX-00001` onward in Vikunja and on GitHub. GitHub issue number N equals ticket number N. Claude comments are authored by the `bot-claude-code` user.

## Loader Changes (2026-12-17 to 2026-12-22)

| Ticket | PR | Change |
|---|---|---|
| SHWX-00059 | #90 | The ocean loader replaces a shipment across both fact tables. ADR 020. The 12 `shipment_id` values found in both ocean tables are valid mixed shipments, not defects |
| SHWX-00065 | #91 | The collision-check test runs on a throwaway PostgreSQL cluster, with no password and no connection to the real database |
| SHWX-00066 | #92 | Same-day loads and re-runs are always allowed in all three modes. Earlier days are still refused. ADR 021 |

## Scratch Table Revoke (SHWX-00057)

On 2026-11-30 `mcp_reader` was found able to insert into and update `scratch.shipment_load_test`, because the grant had been given to PUBLIC. The fix, applied by Tolga and verified with zero writable relations out of 44:

```sql
REVOKE INSERT, UPDATE ON scratch.shipment_load_test FROM PUBLIC;
```

Read-only check on 2026-12-22: PUBLIC holds `SELECT` on that table and nothing else. The old safety test was its only user and was replaced by PR #91, so the table can be dropped.

## Decisions On 2026-12-22

| Ticket | Decision |
|---|---|
| SHWX-00075 | Closed as deferred. Reopen after phase 5 or on request |
| SHWX-00076 | Closed. DDL on the `fact` schema stays a manual step by Tolga. No grant |
| SHWX-00062 | Deferred until just before work starts on the Power BI reporting layer (SHWX-00068) |
| SHWX-00093 | Ocean loader `--dry-run` agreed as a priority, after the existing tickets are cleaned up |
| SHWX-00073 | Direction: keep the newest five files per mode. Details open |
| SHWX-00072 | Closed. The archive's air rows carry carrier codes that also appear in ocean rows. Tolga confirmed they are valid forwarder shipments. All of the codes exist in `core.carrier`. No correction |
| SHWX-00095 | The project update notes are sanitized and published. The ERP name, employer name, real company, vessel and staff names, source status texts and real-name-to-ID pairs were removed. ADR 018 revised |
| SHWX-00096 | Done. Tolga ran `09_drop_scratch_schema.sql` in pgAdmin on 2026-12-22. A read-only query afterwards showed the `scratch` schema and its table gone and the other four schemas untouched (PR #99) |

## Open Items

Open tickets after these decisions: SHWX-00062 (deferred), 00067, 00068, 00073, 00093, 00095 and 00096. The tracker is the source of truth.
