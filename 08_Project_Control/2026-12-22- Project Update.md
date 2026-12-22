# 2026-12-22 Project Update

Covers the period since the 2026-09-30 note. Third-person; Tolga is the project owner.

## State At A Glance

| Area | State |
|---|---|
| Phase 0 and 1 | Complete for Ocean and Air. Ocean was run again on 2026-12-22 (2,572 rows after Tolga removed two containers; Phase 0 gives 2,574). Air last ran 2026-12-17 (52 rows) |
| Phase 2 | Ocean FCL/LCL split, fact tables and both loaders built. Every `run_phase*.py` script has help text, and `07_Documentation/Run Guide.md` gives the run order |
| Fact tables | Ocean load run 20 (2026-12-22): 2,431 FCL rows for 2,421 shipments, 164 LCL rows, 2,572 shipments in total, equal to the load files. Air: 52 rows |
| Load history | 20 runs in `metadata.etl_runs`, including failed and dry runs |
| Public repository | `tolga-balci/shipping-worx` on GitHub. Work since 2026-12-17 went in through pull requests #90 to #110. `AGENTS.md` and `CLAUDE.md` stay local |
| Public board | GitHub project board 2, one issue per ticket. All 96 issues now carry a type label, a topic label and a milestone (Phase 0, 1 or 2) |

## What Happened Since 2026-09-30

- **Fact tables and loaders.** `03_Database/Schema/08_fact_schema.sql` created `fact.ocean_fcl_shipments`, `fact.ocean_lcl_shipments` and `fact.air_shipments`. Early loads failed on a missing table and a missing privilege before the first successes.
- **Ocean container type (SHWX-00069 closeout).** ADR 019: a positive container count with no `container_type` stops Phase 0 and Phase 1, except a closed list of known exceptions. Cargo 7526, 7527 and 7528 (2026) are on that list.
- **Conversion tables.** Five shippers, three vessels and two routes were added to both copies on 2026-12-17.
- **Publication.** The repository went to GitHub with a parentless baseline commit and was then switched to public. Publication rules are in ADR 018.
- **Tickets.** All imported tickets were renumbered to `SHWX-00001` onward in Vikunja and on GitHub. Issue number N equals ticket number N. Claude comments are authored by the `bot-claude-code` user.

## Loader And Script Changes

| Ticket | Change |
|---|---|
| SHWX-00059 | The ocean loader replaces a shipment across both fact tables (ADR 020). Shipments that sit in both ocean tables are valid mixed shipments |
| SHWX-00065 | The collision-check test runs on a throwaway PostgreSQL cluster and never touches the real database |
| SHWX-00066 | Same-day loads and re-runs are always allowed (ADR 021) |
| SHWX-00093 | `--dry-run` for the ocean loader. Both loaders now report failures in plain words that name the cause, not a Python error |
| SHWX-00107 | Help text for all run scripts (`-h`, and the loaders print it when started without arguments). A new Run Guide gives the run order, checks after each step and a stop table. Both loaders ask for confirmation before a real load (`--yes` skips it; a dry run never asks). Every step now compares its input with the file it was built from and stops, naming the step to run first, when the input is older (`input_freshness.py`, 18 checks) |
| SHWX-00109 | Phase 0 deduplicates on booking year plus cargo number (ADR 022, `test_phase0_dedup.py`) |

All eight test suites pass.

## The 47 Leftover Rows And The Deduplication Defect

After the 2026-12-22 reload, 47 September shipments were still in the fact tables, because a load replaces only the shipments named in its files. Cause by group:

| Shipments | Cause |
|---|---|
| 24 | Valid 2025 shipments. A 2026 shipment reuses the cargo number, and Phase 0 deduplicated on the cargo number alone, so it kept the 2026 one and dropped the 2025 one |
| 18 | Dropped by the Phase 0 rule for rows without workable container size data |
| 2 | The newest ERP record has a cancelled route |
| 3 | The known exceptions (cargo 7526, 7527, 7528, decision O11) |

Tolga chose to remove the leftovers and to open a ticket for a lasting loader fix (SHWX-00104, SHWX-00105). The script `03_Database/Procedures/12_Remove_Stale_Ocean_Shipments_2026-12-22.sql` removed 44 shipments (27 FCL and 17 LCL rows); Tolga ran it in pgAdmin and a read-only check confirmed the result. Afterwards the cause of the 24 was found: they were valid shipments, so removing them was a mistake. That was logged as SHWX-00109.

Deduplication key, checked on all 258 raw ocean exports (2,700 shipments by booking year and cargo number):

| Key | Result |
|---|---|
| Cargo number | Drops 47 valid shipments (the defect) |
| Booking year + cargo number | One record per shipment. Chosen |
| Booking year + cargo number + `shipment_key` | `shipment_key` changes between exports for 793 shipments (29%); this key would keep 807 older versions as extra records and the fact tables would count them twice. Not used |

After PR #110 the ocean pipeline was run again. Run 19 was the dry run and run 20 the real load. A read-only check afterwards: all 24 shipments are back, 334 shipments are booked in 2025, no cargo number is shared by two shipments in one booking year, and air is unchanged at 52 rows. Cargo 7526, 7527 and 7528 are in the loaded data. Tolga had asked to be reminded if they turn up again; no action was decided for them.

## Decisions On 2026-12-22

| Ticket | Decision |
|---|---|
| SHWX-00062 | Deferred until just before work starts on the Power BI reporting layer (SHWX-00068) |
| SHWX-00072, 00073 | 00072 closed: the archive's air carrier codes are valid. 00073 closed: keep the newest five files per mode |
| SHWX-00075, 00076 | Closed. DDL on the `fact` schema stays a manual step by Tolga |
| SHWX-00095 | The project update notes are sanitized and published. ADR 018 revised |
| SHWX-00096 | Done. The `scratch` schema was dropped by `09_drop_scratch_schema.sql` |
| SHWX-00104 | Remove the 44 leftovers, with a lasting fix as a separate ticket. Part of the removal turned out wrong, see above |
| SHWX-00105 | A loader meeting a shipment that left the export must stop, as a data quality issue. A new shipment with the same identity replaces the stored one. There is no way past a stop: the source data is fixed and the pipeline run again. Still to settle: what the loader does when `shipment_key` is empty. ADR 020 is revised before any code |
| SHWX-00109 | Deduplicate on booking year and cargo number. `shipment_key` stays out of the key and may only be used in the loader match |
| Tooling | The generic ticket type is the label `task`, because GitHub personal repositories have no issue types |

## Open Items

Open tickets: SHWX-00062 (deferred), 00067, 00068 and 00105. The tracker is the source of truth. Optional clean-up not yet decided: pruning old local `shwx-*` branches.
