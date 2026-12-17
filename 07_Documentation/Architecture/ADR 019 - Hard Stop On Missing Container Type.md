# ADR 019 - Hard Stop On Missing Container Type

- **Status:** Accepted
- **Date:** 2026-12-17
- **Decider:** Tolga
- **Scope:** Ocean Phase 0 and Phase 1

## 1. Context

A shipment with a positive 20' or 40' container count and no container type was, since 2026-09-16, reported as a data-quality warning. Neither phase stopped.

The ERP export is a rolling window: a shipment stops appearing in new files some weeks after booking. Three shipments carried this defect in every file that contained them and left the window before anyone corrected them. No later file can fix them. A warning therefore gives a defect time to become permanent.

## 2. Decision

1. Both ocean runners stop when any consolidated shipment has a container count above zero and no container type. The message names `YUK NO`, `POZISYON NO`, the booking date and the source file.
2. The check lives in `02_Processing/scripts/container_type_gate.py`, shared by both runners. Phase 0 runs it before writing its output; Phase 1 runs it before the first obfuscation step.
3. An empty or whitespace-only type counts as missing. Phase 0 holds an empty cell as `""` in memory, while Phase 1 reads the same cell back as `NaN`.
4. The three shipments already past the export window are listed in `config.CONTAINER_TYPE_KNOWN_EXCEPTIONS`, keyed by booking year, cargo ID and position ID. They continue to warn and are otherwise processed as before. They were not deleted: they aged out of the export together with their neighbouring shipments.
5. The exception list is closed. A new entry requires an explicit decision by Tolga and a revision of this ADR.

## 3. Consequences

- A new occurrence blocks the ocean run until it is corrected at the source.
- The check runs on consolidated data. A defective row that a later file has already corrected does not stop the run.
- The three excepted shipments remain without a container type or container code downstream.

## 4. Alternatives Rejected

| Alternative | Reason |
|---|---|
| Keep the warning only | The three shipments show that a warning can go unresolved until the source data is no longer available. |
| Exempt all files dated before a cutoff | Broader than needed; only three shipments are affected. |
| Delete the three shipments | They were not deleted in the source. Absence from later files is normal for this export. |

## 5. Verification

- `test_container_type_gate.py`: 15 scenarios.
- Real runners on a scratch copy of the source files as of 2026-12-17: the three known shipments warn; a newly blanked type stops Phase 1; withdrawing one exception stops Phase 0; neither stopped run wrote an ocean output file.
