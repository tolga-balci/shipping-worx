# ADR-010 — Canonical Directory Structure (01–09 Architecture)

- **Status:** Accepted
- **Date:** 2026-05-22
- **Amended:** 2026-07-19
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx

## 1. Context

The Shipping-Worx project requires a scalable, maintainable structure that:
- Aligns with the core system loop: **Ingest → Store → Act**
- Separates concerns across ingestion, processing, storage, and outputs
- Supports GitHub + Copilot usage (code clarity, predictability)
- Avoids mixing:
  - raw data vs processed outputs
  - execution logs vs documentation
  - experimental work vs production logic

Previous challenges:
- Mixed ingestion approaches (Email_Attachments vs Raw_Excel vs typed folders)
- Unclear boundaries between data, logic, and outputs
- Risk of architectural drift without strict structure

## 2. Decision

> The project will strictly follow a **layered directory architecture** using a numbered top-level structure:

01_Ingestion
02_Processing
03_Database
04_Exports
05_PowerPlatform
06_Datasets
07_Documentation
08_Project_Control
09_Portfolio_Output

Each directory represents a **specific responsibility layer** within the system.

## 3. Rationale (Why This Decision Was Chosen)

| Factor | Explanation |
|---|---|
| Conceptual clarity | Direct mapping to Ingest → Process → Store → Act |
| Separation of concerns | Prevents mixing responsibilities |
| Determinism | Folder defines purpose unambiguously |
| Maintainability | Clean boundaries reduce long-term entropy |
| Copilot efficiency | Predictable structure improves code suggestions |

## 4. Benefits (What We Gain)

| Benefit | Impact |
|---|---|
| Standardized architecture | Faster onboarding and navigation |
| Reduced ambiguity | Each artifact has a clear location |
| Modular scaling | New features fit into predefined layers |
| Cleaner debugging | Issues isolated by layer |
| Improved Copilot output | Context is clearer for code generation |

## 5. Trade-offs (What We Accept)

| Area | Impact |
|---|---|
| Rigidity | Less freedom for ad-hoc folder creation |
| Migration cost | Existing files must be reorganized |
| Initial effort | Requires strict discipline during setup |
| Learning curve | Requires understanding layer responsibilities |

## 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|---|---|---|
| File doesn't clearly belong to one layer | Misplacement | Define placement rules in documentation |
| Cross-layer logic (e.g. ETL + DB migration) | Boundary confusion | Place based on **primary responsibility** |
| Temporary or experimental files | Pollution of structure | Use `_Archive/` or project control |
| Growth of new domains (e.g. Rail, Road) | Structure fragmentation | Extend within existing layers (e.g. ingestion subfolders) |
| Personal/scratch folders outside the numbered layers (New — 2026-07-19) | Ambiguity about whether they're governed by this ADR | Explicitly out of scope — see §7A |
| A live ingestion path and a reference-data path both claim the same folder (New — 2026-07-19) | Folder does two jobs, boundary silently erodes | Each folder gets exactly one responsibility; live ingestion paths belong under `01_Ingestion` only — see §7A |

## 7. Layer-by-Layer Definition

| Folder | Responsibility |
|---|---|
| **01_Ingestion** | Raw data entry point (directory-driven routing) |
| **02_Processing** | Parsing, transformation, ETL pipelines |
| **03_Database** | Schema, SQL, staging, data modeling |
| **04_Exports** | Outputs for business consumption |
| **05_PowerPlatform** | Power BI, Power Apps, flows |
| **06_Datasets** | Reference data, sample data, controlled datasets |
| **07_Documentation** | Stable system knowledge (architecture, ADRs) |
| **08_Project_Control** | Execution tracking (weekly notes, decisions) |
| **09_Portfolio_Output** | Presentation-ready artifacts |

## 7A. Layer Definitions Clarified in Practice (New — 2026-07-19)

Two of the layers above were, until 2026-07-19, sharing a responsibility they should not have shared: the live symlinked source-file drop zone lived under `06_Datasets/Source Files/{ocean,air}`, meaning `06_Datasets` was simultaneously "reference/controlled datasets" (its defined role) and "where live daily source files arrive" (properly `01_Ingestion`'s role). This is now corrected:

- **`01_Ingestion`** is the *only* live entry point for source files. Concretely: `01_Ingestion/Raw/{ocean,air}/incoming/`, each a symlink to the external source project's corresponding folder — shared, not duplicated, and treated as read-only from Shipping-Worx's side. `01_Ingestion/Raw/{ocean,air}/processed/` and `.../failed/` are real local folders used for post-run bookkeeping. Full model and rationale in ADR_008 §2A.
- **`06_Datasets`** is reference/controlled datasets only, per its original definition above — no live ingestion path lives here as of 2026-07-19. It currently holds `Company Data/` (Tolga's manual post-processing archive of completed work — not a Git/sensitive-data concern, since it's Shipping-Worx's own data, not the external source project's) and an empty, currently-unused `Source Files/` reserved for future controlled reference data (e.g. UN/LOCODE lists).
- **`02_Processing`** additionally holds `phase0_output/` — Phase 0's consolidated Excel output. This is a mid-pipeline transformation artifact (input to Phase 1's obfuscation step), not a reference dataset and not a final business export, so it belongs in `02_Processing` per this ADR's own definition above, not in `06_Datasets` or `04_Exports`.

## 7B. Folders Outside the Numbered Structure (New — 2026-07-19)

Three top-level folders exist alongside the numbered 01–09 structure and are **explicitly out of scope of this ADR** — not governed by the layer rules above, not subject to the "no ambiguous folders" acceptance criterion in §10:

| Folder | Purpose |
|---|---|
| `_Archive/` | Superseded work, including `Dataverse Roadmap/` — an earlier architectural direction (Microsoft Dataverse) abandoned in favor of PostgreSQL. Kept for historical reference only. |
| `Claude/` | Tolga's personal notes about working with Claude. Not project documentation. |
| `Study Files/` | Downloaded learning materials (e.g. Microsoft Learn). Not project documentation. |

These are personal/scratch space by design and should not be folded into the 01–09 structure.

## 8. Consequences (System Impact)

### ✅ Positive
- Clear architectural mental model
- Strong separation between system layers
- Enables scalable growth and refactoring
- Easier automation and orchestration design

### ❌ Negative
- Requires discipline when adding new content
- Some initial friction in file placement decisions
- Refactor needed for legacy structure

## 9. Implementation Notes

### Folder Structure (final form, as originally decided)

01_Ingestion/
02_Processing/
03_Database/
04_Exports/
05_PowerPlatform/
06_Datasets/
07_Documentation/
08_Project_Control/
09_Portfolio_Output/

### 9A. Actual Folder Structure, Current State (New — 2026-07-19)

```
Shipping-Worx/
├── 01_Ingestion/
│   └── Raw/
│       ├── ocean/{incoming (symlink), processed, failed}
│       └── air/{incoming (symlink), processed, failed}
├── 02_Processing/
│   ├── data/{staff,profit}
│   ├── docs/
│   ├── logs/
│   ├── obfuscation/        (reserved — Phase 1 target)
│   ├── phase0_output/
│   └── scripts/
├── 03_Database/
│   └── {Schema, Exploration populated; Functions, Indexes, Procedures,
│         Validation, Views reserved for future use}
├── 04_Exports/
├── 05_PowerPlatform/
├── 06_Datasets/
│   ├── Source Files/        (reserved, currently empty)
│   └── Company Data/        (Tolga's manual post-processing archive)
├── 07_Documentation/
│   └── Architecture/        (canonical ADR source — see note below)
├── 08_Project_Control/
├── 09_Portfolio_Output/
├── _Archive/                (out of scope — see §7B)
├── Claude/                  (out of scope — see §7B)
└── Study Files/             (out of scope — see §7B)
```

**Note on `07_Documentation/Architecture`:** this OneDrive folder is the canonical, authoritative copy of every ADR. Any copy held elsewhere (e.g. an AI assistant's project-file snapshot) is a working reference only and must be kept in sync manually against this folder, not treated as a second source of truth.

### Key Enforcement Rules

- Files must be placed based on **function, not convenience**
- No duplicate responsibilities across folders
- No mixing of:
  - ingestion data with datasets
  - documentation with execution logs

## 10. Validation & Acceptance Criteria ✅

| Criteria | How to Verify |
|---|---|
| All files map clearly to a layer | Manual review of root directories |
| No ambiguous folders exist | No "misc" or generic folders (`_Archive/`, `Claude/`, `Study Files/` are explicitly exempted per §7B, not "misc") |
| Scripts run correctly after restructuring | Execution testing — confirmed 2026-07-19, both Phase 0 runners |
| Team (user) can navigate system intuitively | Self-check: "Can I find X in 5 seconds?" |
| No single folder serves two conflicting responsibilities (New) | Manual review — the `06_Datasets`/`01_Ingestion` overlap found 2026-07-19 is the pattern to watch for |

## 11. Alternatives Considered

| Option | Why Rejected |
|---|---|
| Flat folder structure | Does not scale for complex systems |
| Domain-only grouping (Air/Ocean everywhere) | Breaks processing/data separation |
| Tool-based grouping (Python / Power BI / SQL) | Mixes responsibilities across lifecycle |
| Folding `_Archive/`, `Claude/`, `Study Files/` into the numbered structure (New) | They're personal/scratch by nature, not project artifacts — forcing them into a layer would misrepresent what they are |

## 12. References

- Shipping-Worx roadmap (Ingest → Store → Act model)
- Current directory structure implementation
- Related ADRs:
  - ADR-009 — Ingestion → Store → Act Architecture *(note: this ADR's original §12 lists "ADR-005" for this reference — internal ADR numbering has drifted from filenames in several documents; tracked separately, not corrected here to avoid conflating two unrelated fixes in one amendment)*
  - ADR-008 — Directory-Based Ingestion Routing (amended 2026-07-19 — see ADR_008 §2A for the ingestion folder model referenced in §7A above)
