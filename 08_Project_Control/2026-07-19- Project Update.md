---
title: Directory Restructuring, Config Cleanup, and Carrier Standardization Closeout
date: 2026-07-19
tags: [directory-structure, config-py, adr, gitignore, carrier-standardization, closeout]
aliases: [2026-07-19-closeout]
status: reference
source: conversation (2026-07-19, two sessions)
related: [[2026-07-17 Air Phase 0 and Open Threads Closeout]]
---

# Directory Restructuring, Config Cleanup, and Carrier Standardization Closeout

## Reason

Two separate threads closed out today: a full audit-and-fix pass on the project's
directory structure and ADR documentation (this note's primary focus), and the
tail end of carrier name standardization work started earlier the same day.
Written to give a single point of reference for what changed, why, and what's
still open going into Phase 1.

## Thread 1 — Directory Restructuring & Documentation Cleanup

### What changed

**Ingestion path decoupled from `06_Datasets`.** Live source files were being
read from `06_Datasets/Source Files/{ocean,air}` — a folder ADR_010 defines as
reference/controlled data, not a live ingestion path. That folder was doing
two jobs at once. Corrected:

```
01_Ingestion/
└── Raw/
    ├── ocean/{incoming (symlink), processed, failed}
    └── air/{incoming (symlink), processed, failed}
```

`incoming/` stays a symlink to the external source project's folder (no file
duplication, unchanged target). `processed/` and `failed/` are real local
folders — copy-based bookkeeping, never a move, so nothing ever mutates the
shared symlinked folder.

**File-mover model agreed (design only — not yet built, see Open Items):**

| Outcome | When | Where |
|---|---|---|
| Corrupt/unreadable file | Immediately | `failed/` |
| Full run succeeds incl. DB write | Batched, after DB confirmation | `processed/` |
| Schema validation failure (`PipelineValidationError`) | Never automatic | Stays in `incoming/` — forces manual fix before the pipeline runs again |
| Genuine crash | Nothing moves | `incoming/` unchanged, safe retry |

`processed/` is deliberately defined as "confirmed in the database," not just
"parsed OK" — closes a gap where a file could be marked processed even if the
DB write later failed.

**Phase 0 output relocated.** `06_Datasets/` → `02_Processing/phase0_output/`
— it's a mid-pipeline artifact, not a reference dataset.

**Cleanup:** deleted the orphaned `02_Processing/database/` folder and the
empty duplicate `02_Processing/06_Datasets/Source Files/ocean`.

**`config.py` rewritten** for all of the above — new path constants, removed
constants with no remaining references (`SOURCE_FILES_DIR`, `DATASETS_DIR`,
`OCEAN_ARCHIVE`/`AIR_ARCHIVE`), stale label strings fixed in both Phase 0
runners.

**Verified end-to-end post-restructure:** Ocean 1397 rows, Air 13 rows, 0
errors, both runs clean against the new paths.

**`.gitignore` audited.** `Company Data/` confirmed properly excluded.
Two real gaps found and closed: `02_Processing/phase0_output/` (holds real,
pre-obfuscation shipment data) and a case-sensitivity bug on
`02_Processing/Obfuscation` vs. the actual lowercase folder name.

**ADRs corrected:**

| ADR | Fix |
|---|---|
| ADR_008 | Amended with the ingestion folder model above |
| ADR_010 | Amended with current tree; `_Archive`/`Claude`/`Study Files` formally out of scope |
| ADR_001, 002, 003, 006, 007, 012 | Internal header numbers fixed — filenames had been renumbered at some point, internal text never updated |
| ADR_002, ADR_012 | `core.customers`/`core.vendors` → `core.customer`/`core.vendor` (actual schema is singular); two independent bugs fixed in ADR_012's reference SQL (`h.company_id` → `h.customer_id`; a join comparing `v.vendor_name = v.vendor_id` — same-table typo — → `h.vendor_id = v.vendor_id`) |
| ADR_001 | Added verification note confirming git-ignore coverage |
| ADR_011 | Marked superseded by ADR_002, ADR_009, ADR_012 |

**New:** `_Archive/Dataverse Roadmap/README.md` — short note explaining the
abandoned Dataverse direction, for future reference.

## Thread 2 — Carrier Name Standardization

Closed out earlier today, in a separate session. Summarized here for a
complete daily record.

- Built `core.carrier` — the dimension table resolving carrier identity
  across `history.shipments_archive` (`mother_carrier_code`/`mother_carrier_name`)
  and new ocean/air source data (`HAT ADI`/`Hat Adı`).
- Natural key: `carrier_code` (renamed from `mother_carrier_code` — the
  column holds feeder, mother-vessel, *and* airline codes, not just
  mother-vessel codes).
- SCAC codes (4-letter alpha) for ocean/freight-forwarders; IATA AWB
  prefixes (3-digit numeric) for air, both in `carrier_code`, flagged by
  `is_scac`. Separate `iata_code VARCHAR(2)` column for the 2-letter IATA
  commercial designator.
- `is_canonical` added to resolve carriers with multiple historical codes
  (DHL, DSV, DB Schenker, Kuehne & Nagel, Savino del Bene, MSC) to a single
  ETL target per mode, determined empirically from actual mode-usage counts
  in `history.shipments_archive` — not assumed.
- DSV deliberately has **no** canonical air code — zero air history exists
  for DSV under any code, so an unprecedented DSV/air combination will hard
  fail validation for manual review rather than silently resolving to one
  of DSV's ocean-only codes.
- Final table: 52 rows (45 from history, 2 new ocean carriers — TRKU/Turkon,
  MKLU/Medkon — 5 new air carriers). Table comments document that
  `source = 'history'` rows aren't guaranteed to match current
  NMFTA-registered codes.
- `OCEAN_CARRIER_ALIAS_MAP` / `AIR_CARRIER_ALIAS_MAP` in `config.py` were
  **designed, not yet implemented** — deliberately deferred to Phase 1's
  obfuscation work. Confirmed today (during this closeout) that they were
  never actually written to `config.py`, so today's `config.py` rewrite in
  Thread 1 did not delete anything — they simply don't exist yet.

## Open Items

- [ ] File-mover logic (copy-to-`processed`/`failed`, DB-confirmation gate)
      — design agreed in Thread 1, not yet built. Deferred: needs the
      Phase 1 DB-write step designed alongside it, not before it.
- [ ] `OCEAN_CARRIER_ALIAS_MAP` / `AIR_CARRIER_ALIAS_MAP` — add to
      `config.py` when obfuscation work starts.
- [ ] Business decision pending: whether to retroactively correct
      `mother_carrier_code` values in `history.shipments_archive` for
      mode-consistency (flagged in Thread 2 — conflicts with the existing
      FREEZE/CLUSTER optimization on that read-only table if done).
- [ ] Fact table design and FK relations from `history.shipments_archive`
      and future fact tables back to `core.carrier` — parked until
      obfuscation settles the final table shape.
