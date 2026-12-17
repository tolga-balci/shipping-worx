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
- Shipments absent from both files are untouched.

## 5. Alternatives Rejected

| Alternative | Reason |
|---|---|
| Enforce one table per `shipment_id` | Breaks mixed shipments, which are valid. |
| Periodic cleanup of IDs found in both tables | Cannot tell a stale row from a mixed shipment reliably, and leaves wrong data in place between runs. |
| Merge the two fact tables | A schema redesign to fix a loader defect. |

## 6. Verification

`test_ocean_load_replace.py` runs the loader against a throwaway PostgreSQL cluster: nine scenarios, including both directions of a type change, mixed shipments, both kinds of collision and a stale file. Against the previous loader, five of them fail; with this change, all pass.
