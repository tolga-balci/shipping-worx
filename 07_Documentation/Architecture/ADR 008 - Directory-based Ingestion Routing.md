# ADR-008 — Directory-Based Ingestion Routing

- **Status:** Accepted
- **Date:** 2026-05-22
- **Amended:** 2026-07-19

## 1. Context

Current ingestion includes:
- Raw Excel and email attachments 
- Utilities like `filename_parser.py`

Problems:
- File naming inconsistencies
- Complex routing logic
- Hard debugging

## 2. Decision

> Ingestion routing will be directory-based instead of filename-based.

## 2A. Ingestion Folder Model (New — 2026-07-19)

The directory-based routing decided above is now implemented as a three-folder model per transport mode:

```
01_Ingestion/
└── Raw/
    ├── ocean/
    │   ├── incoming/    ← symlink to the external source project's ocean folder
    │   ├── processed/   ← real local folder
    │   └── failed/      ← real local folder
    └── air/
        ├── incoming/    ← symlink to the external source project's air folder
        ├── processed/   ← real local folder
        └── failed/      ← real local folder
```

**`incoming/` is a symlink, not a copy.** Shipping-Worx shares source files with another project rather than duplicating them, to avoid maintaining two copies of the same data. `incoming/` is treated as read-only from Shipping-Worx's side — nothing in this pipeline ever writes into or moves files out of it.

**`processed/` and `failed/` are real local folders, not part of the symlink.** This is deliberate: since `incoming/` is shared with another project, moving files out of it would mutate a folder that project also depends on. All bookkeeping happens by *copying* into these two local folders, never by moving files within the symlinked source.

**`processed/` means "confirmed in the database," not "successfully parsed."** A file is only copied into `processed/` after a full run succeeds *including* the database write — not at the moment it passes schema validation. This matters because a file can pass validation individually but still have none of its rows survive deduplication (a newer file superseded every key it contained), or the run can fail later at the DB-write step for unrelated reasons. Filing a file as "processed" before the DB write is confirmed would let `processed/` silently misrepresent what's actually in the database — exactly the kind of silent bad state ADR_006 and ADR_009 already prohibit at the schema level. This ADR extends that same guarantee to the filesystem bookkeeping layer.

**Corrupt/unreadable files are the one exception — they move to `failed/` immediately.** These are caught per-file in `folder_sweeper.py` as generic exceptions (not `PipelineValidationError`) and are already excluded from that run's batch the instant they're detected. Filing them immediately is safe because they were never going to be part of the atomic DB write to begin with.

**Files that trigger a schema-validation failure (`PipelineValidationError`) are deliberately NOT moved to `failed/`.** They stay in `incoming/`. This means the next run will hit the same file, fail the same way, and halt again — blocking every other file in that run, including newly-arrived good ones — until the file is manually fixed or removed. This is an intentional choice, not an oversight: it forces manual attention to schema drift rather than letting the pipeline quietly route around it. Consistent with ADR_006's stated priority — correctness over availability — and with the existing behavior of `folder_sweeper.py`, which already halts the entire sweep (not just that one file) the moment a `PipelineValidationError` is raised.

**A genuine crash (killed process, OOM, power loss) moves nothing.** The `processed/` batch-move only executes inside the normal success path, after DB confirmation. If the process dies before reaching that point, no move ever happens — `incoming/` is left exactly as it was, and the next run starts from an unambiguous, fully-consistent state. This is what makes the model all-or-nothing in practice, not just in intent.

See `config.py` for the corresponding path constants (`SOURCE_OCEAN`, `SOURCE_AIR`, `OCEAN_PROCESSED`, `OCEAN_FAILED`, `AIR_PROCESSED`, `AIR_FAILED`), updated 2026-07-19.

## 3. Rationale

| Factor | Explanation |
|---|---|
| Simplicity | Removes parsing logic |
| Determinism | Folder = type |
| Debuggability | File origin is explicit |

## 4. Benefits

| Benefit | Impact |
|---|---|
| Predictable pipelines | No conditional logic |
| Lower error rate | No naming dependency |
| Copilot optimization | Strong patterns |

## 5. Trade-offs

| Area | Impact |
|---|---|
| Duplication | Separate ETLs |
| Structure discipline | Must enforce directory usage |

## 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|---|---|---|
| Mixed input | Wrong pipeline | Pre-router |
| New shipment types | Expansion complexity | Extend structure |
| Schema validation failure (New — 2026-07-19) | Blocks all subsequent runs, including unrelated good files | Intentional — forces manual fix before the pipeline resumes, per ADR_006's correctness-over-availability stance |
| Mid-run crash (New — 2026-07-19) | Partial/inconsistent bookkeeping between `incoming/` and `processed/` | `processed/` batch-move only happens after DB confirmation; a crash before that point moves nothing, leaving `incoming/` consistent for retry |

## 7. Consequences

### ✅ Positive
- Cleaner ingestion architecture

### ❌ Negative
- Requires refactoring `filename_parser.py`

## 8. Implementation Notes

**Original (2026-05-22):**
```
01_Ingestion/raw/
    ocean/
    air/
```

**Current (amended 2026-07-19):**
```
01_Ingestion/Raw/
    ocean/
        incoming/    (symlink)
        processed/
        failed/
    air/
        incoming/    (symlink)
        processed/
        failed/
```

This location was previously implemented (incorrectly) as `06_Datasets/Source Files/{ocean,air}`, symlinked directly — a folder ADR_010 defines for reference/controlled datasets, not live ingestion. Corrected 2026-07-19 to restore the separation ADR_010 originally intended.

## 9. Validation & Acceptance Criteria ✅

| Criteria | How to Verify |
|---|---|
| No filename parsing in ETL | Code review |
| Files processed by folder | Run test |
| `processed/` only contains DB-confirmed files (New) | Compare `processed/` contents against DB ingestion log after a run |
| `incoming/` untouched after a simulated crash (New) | Kill the process mid-run; confirm no files moved |

## 10. Alternatives Considered

| Option | Why Rejected |
|---|---|
| Filename parsing | Fragile |
| Moving files out of the symlinked `incoming/` (New) | Would mutate a folder shared with another project |
| Filing schema-failure files to `failed/` automatically (New) | Would let the pipeline silently continue past unresolved schema drift on future runs |
