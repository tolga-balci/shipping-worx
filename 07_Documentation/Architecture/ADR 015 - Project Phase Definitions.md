## ADR 015 - Project Phase Definitions

- **Status:** Accepted
- **Date:** 2026-08-14
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx


### 1. Context

The project's phase list (Phase 0 through Phase 5) has existed only in
the Claude.ai project instructions since the project began — it was never
captured in an ADR. As the pipeline was actually built, the Phase 0 and
Phase 1 milestones diverged from that original text:

- The project instructions originally read:
  - Phase 0: Complete data obfuscation in the daily reports.
  - Phase 1: Ingest the daily updates to the database table(s).
- What was actually built (per `run_phase0_ocean_consolidation.py`,
  `run_phase0_air_consolidation.py`, and the Phase 1 obfuscation engine
  work) is the reverse pairing: Phase 0 performs no obfuscation at all —
  it sweeps and consolidates raw daily files into one flat workbook.
  Obfuscation is Phase 1's responsibility, and Phase 1 also carries the
  data through to database import once obfuscation is finalized.

This ADR exists to record the correct phase definitions in the canonical
architecture record, so future work (and any other document referencing
"Phase 0" or "Phase 1") has one authoritative source instead of relying
on a project-settings field with no version history.


### 2. Decision

The project's six phases are defined as follows:

| Phase | Milestone |
|---|---|
| Phase 0 | Consolidate the daily raw reports (ocean + air) into one flat, pre-obfuscation dataset. No obfuscation, no database write. |
| Phase 1 | Obfuscate the consolidated data, then ingest the obfuscated result into the PostgreSQL database. |
| Phase 2 | Create Power BI dashboards. |
| Phase 3 | Import/create HR data. |
| Phase 4 | Implement HR metrics into the dashboards. |
| Phase 5 | Implement Power Platform automations. |

Phase 0 and Phase 1 are corrected from their original wording. Phases 2
through 5 are unchanged — they are recorded here for the first time as
part of consolidating the full phase list into one canonical document,
not because their definitions changed.


### 3. Rationale

| Factor | Explanation |
|---|---|
| Single source of truth | The phase list previously lived only in Claude.ai project instructions — a UI field with no version history and no place in the architecture record. |
| Consistency with built code | Phase 0 scripts (`run_phase0_ocean_consolidation.py`, `run_phase0_air_consolidation.py`) explicitly state they perform no obfuscation and no database write. Phase 1 work (the obfuscation engine, 12 steps complete as of 2026-08-14) explicitly precedes database import. Renaming the ADR to match the code was judged lower-risk than renaming the code, scripts, folder (`02_Processing/obfuscation/` is documented as "Phase 1 target" in ADR_010), and multiple existing ADRs to match the original instructions text. |
| Traceability | Any future confusion between "what Phase 0/1 means" and "what the instructions said" can be resolved by pointing to this ADR instead of re-deriving it from code comments. |


### 4. Benefits

| Benefit | Impact |
|---|---|
| Removes ambiguity | One document defines what each phase milestone is, instead of two conflicting sources (instructions text vs. code/ADR usage). |
| Protects existing work | No renaming required in `config.py`, the Phase 0 runners, `obfuscation_engine.py`, ADR_006, ADR_009, or ADR_010 — all of which already use "Phase 0 = consolidation" and "Phase 1 = obfuscation" implicitly. |
| Documents the full roadmap | Phases 2-5, previously undocumented outside the project instructions, now have a canonical record. |


### 5. Trade-offs

| Area | Impact |
|---|---|
| Original instructions text | Was wrong from the start (or became wrong without being updated) — this ADR does not explain why the drift occurred, only that it did and which version is authoritative. |
| Sync burden | The Claude.ai project instructions field must be manually updated to match this ADR (see companion action) — no automated sync exists between the two. |


### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|---|---|---|
| Project instructions field is edited again later and drifts from this ADR | Same confusion recurs | This ADR is the canonical source per ADR_010's documentation model; the instructions field should always be checked against it, not the reverse |
| Future portfolio write-up (`09_Portfolio_Output/`) describes phases using the original wording | Public-facing inconsistency | Reference this ADR when drafting portfolio/case-study content describing project phases |


### 7. Consequences

#### ✅ Positive
- One canonical, version-controlled definition of all six project phases
- No code, script, or existing ADR needs to change

#### ❌ Negative
- Requires a manual, one-time correction to the Claude.ai project instructions field (outside this ADR's control)


### 8. Implementation Notes

No code or database changes. This ADR is documentation-only.

Companion action: the Claude.ai project instructions field (visible at
the top of every conversation in this project) must be manually edited
to match Section 2 above. This is a UI-only field with no file
representation, so it cannot be updated by any assistant tool — it
requires direct edit by the project owner.


### 9. Validation & Acceptance Criteria ✅

| Criteria | How to Verify |
|---|---|
| Phase 0/1 definitions match actual script behavior | Cross-check against `run_phase0_ocean_consolidation.py`, `run_phase0_air_consolidation.py`, and `obfuscation_engine.py` docstrings |
| Project instructions field matches this ADR | Manual review of Claude.ai project settings |


### 10. Alternatives Considered

| Option | Why Rejected |
|---|---|
| Rename code/scripts/folders to match the original instructions wording (Phase 0 = obfuscation, Phase 1 = ingestion) | Would require renaming `02_Processing/obfuscation/` (documented in ADR_010 as "Phase 1 target"), touching ADR_006, ADR_009, and ADR_010's existing phase references, and re-labeling completed, tested pipeline work for no functional gain |
| Leave the discrepancy undocumented | Original problem — no canonical record, repeated confusion in future sessions |
