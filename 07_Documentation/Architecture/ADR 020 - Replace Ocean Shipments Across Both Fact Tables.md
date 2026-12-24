# ADR 020 - Replace Ocean Shipments Across Both Fact Tables

- **Status:** Accepted
- **Date:** 2026-12-17
- **Scope:** `run_phase02_ocean_fcl_lcl_load.py`
- **Related:** ADR 003 (Type 1 latest-only model), ADR 016 (`shipment_id`)
- **Ticket:** SHWX-00059

## 1. Context

Ocean shipments are split into `fact.ocean_fcl_shipments` (whole containers) and `fact.ocean_lcl_shipments` (part containers). The loader replaces data with delete-then-insert per `shipment_id`, and originally did so one table at a time, deleting only the IDs found in that table's file.

That leaves rows behind when a shipment changes load type between exports: a shipment loaded as FCL and later exported as LCL only never appears in the next FCL file, so its FCL rows are never deleted. The collision check had the same blind spot, comparing incoming rows with their target table only.

## 2. Decision

The FCL file and the LCL file are loaded as one unit:

1. Run every check on both files before the first write: freshness of each file, and `shipment_id` collisions within the two files and against both tables.
2. Delete the union of the `shipment_id` values of both files from both tables.
3. Insert each file into its table.

All three steps share one transaction.

## 3. What This Does Not Mean

A `shipment_id` present in both tables is **not** an error. A mixed shipment, for example three full containers and a quarter container, has FCL rows for the whole containers and an LCL row for the rest. No constraint or cleanup may assume that a shipment belongs to exactly one of the two tables.

## 4. Consequences

- A shipment's rows in both tables always come from the same load.
- The two files must come from the same split run. Pairing an FCL file with an unrelated LCL file would remove the other half of any mixed shipment present in only one of them.
- Shipments absent from both files were untouched. Since the revision in section 7 they stop the load instead.

## 5. Alternatives Rejected

| Alternative | Reason |
|---|---|
| Enforce one table per `shipment_id` | Breaks mixed shipments, which are valid. |
| Periodic cleanup of IDs found in both tables | Cannot tell a stale row from a mixed shipment reliably, and leaves wrong data in place between runs. |
| Merge the two fact tables | A schema redesign to fix a loader defect. |

## 6. Verification

`test_ocean_load_replace.py` runs the loader against a throwaway PostgreSQL cluster: nine scenarios, including both directions of a type change, mixed shipments, both kinds of collision and a stale file. Against the previous loader, five of them fail; with this change, all pass.

## 7. Revision 2026-12-24: A Load Stops When A Stored Shipment Has No Match In The New Files

**Ticket:** SHWX-00105. **Status of this section:** accepted on 2026-12-24 with Tolga's decisions, built for both loaders (SHWX-00105). Sections 1 to 6 stay as accepted.

### 7.1 Context

A load replaces only the shipments named in its files. A stored shipment that is missing from a newer export stays in the tables and nothing reports it. On 2026-12-22 this left 47 September rows behind. Part of them looked stale but were valid shipments that Phase 0 had dropped by mistake (SHWX-00109, ADR 022).

### 7.2 Decision

1. **Rows without a `shipment_key` are not loaded.** The loader leaves out every row whose `shipment_key` is empty, in both files, and lists them in plain words (count, `shipment_id`, cargo number, booking year). This is a notice, not a stop. The reason: the match rule below needs all three parts.
2. **Match check.** Before the first write, after the checks in section 2, the loader compares the stored shipments with the shipments that remain in both files. A stored shipment whose `shipment_id` is in neither file is **unmatched**. A new shipment replaces a stored one when the booking year, the `shipment_key` and the cargo number (`cargo_id`) are all equal, even if the position number differs. That stored shipment is then part of the replacement and not unmatched.
3. **Stop.** If any shipment is unmatched, the loader stops. It changes nothing and records the stop in `metadata.etl_runs` like any failed run. There is no option to continue past the stop. The source data is fixed and the pipeline run again, as with every other data quality stop.
4. **The dry run fails the same way.** It runs the same checks, prints the same report, exits with the same error and is recorded as a failed dry run. A dry run that passes while a real load would stop is not allowed.
5. **The error report gives details.** The same text appears in the loader and in the dry run. For each unmatched stored shipment it names `shipment_id`, booking year, cargo number, `shipment_key`, the table or tables that hold it, and the load date of the stored row. It also names the closest shipment in the new files, if there is one, and which of the three parts differ (year, key, cargo number), so the cause can be read from the message: for example "same year and cargo number, different `shipment_key`". It ends with the next step in words.

### 7.3 Why These Three Parts

| Candidate | Result on the 2026-12-22 data |
|---|---|
| `cargo_id` alone | Would merge the 24 valid 2025 shipments into 2026 shipments that reuse their cargo number |
| `shipment_key` alone | 52 keys are shared by several shipments and 20 stored shipments have none |
| Booking year + `shipment_key` + `cargo_id` | Separates the 24. Needs all three parts, so a shared key alone cannot merge two shipments |

### 7.4 Consequences And Known Risks

- **20 stored ocean shipments have an empty `shipment_key`** (read-only count, 2026-12-24; air has none). Under rule 1 they are not loaded again, so the first load after this change stops and lists them. They leave the fact tables only through a numbered cleanup script that Tolga runs in pgAdmin, with a read-only check before and after. Until then every load stops. Reports built on the fact tables lose these 20 shipments (about 0.8% of 2,572).
- `shipment_key` is not stable over time: it differs between exports for 793 of 2,700 shipments (ADR 022), and 14 shipments change position. A shipment that changes both position and key cannot be matched, so the old one is listed as unmatched and the load stops. The source data is then checked by hand. No bypass is offered, so a stop of this kind blocks loads until the data is corrected. Tolga accepted this on 2026-12-24.
- Cargo 7526, 7527 and 7528 (decision O11) are in the December data now, so they do not appear as unmatched in the current load. A later export without them would list them in the first stop.
- Air: `run_phase02_air_load.py` follows the same steps (empty key rows not loaded, match check, stop, dry run that fails the same way, detailed report). No stored air row has an empty key today.

### 7.5 Decisions Taken

| Question | Decision (Tolga, 2026-12-24) |
|---|---|
| Empty `shipment_key` | The loader drops those rows: they are not loaded |
| Dry run | Fails the same way as a real load |
| Report | The match rule (booking year, `shipment_key` and cargo number equal) is reported with details in both the loader and the dry run errors |
| Air loader | Follows the same steps as the ocean loader |
| A shipment that changes both position and `shipment_key` | Cannot be matched; the stop is accepted |

### 7.6 Verification

`test_ocean_load_replace.py` (28 scenarios) and `test_air_load_match.py` (8 scenarios) run the loaders on a throwaway PostgreSQL cluster:

- an unmatched stored shipment stops the load and leaves both tables unchanged;
- a replaced shipment with a new position and the same year, key and cargo number does not stop it;
- the 2025 and 2026 reuse of a cargo number is not merged;
- rows with an empty key are not inserted, and are listed;
- the stop message names the shipment, the differing parts and the next step in plain words;
- the dry run prints the same message, exits with the same code and is recorded as failed.

The 20 stored ocean shipments without a `shipment_key` are removed by `03_Database/Procedures/13_Remove_Ocean_Shipments_Without_Key_2026-12-24.sql`, run by Tolga, before the next load.
