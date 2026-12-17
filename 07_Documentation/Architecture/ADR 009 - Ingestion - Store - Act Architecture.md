# ADR-009 — Architecture Aligns to Ingest → Store → Act

<!-- NOTE (2026-09-16): This ADR's high-level Ingest -> Store -> Act
     folder mapping (Section 8) remains broadly accurate -- 01_Ingestion,
     02_Processing, and 03_Database really do correspond to those
     stages in the real, built pipeline. Only the raw.*/stg.* database-
     schema layering this ADR implicitly assumes ("Store" = a staged,
     multi-schema database layer) has been retired -- see ADR 007's own
     Superseded Note for the full reasoning and empirical verification.
     This ADR is not itself marked Superseded, since its actual claim
     (folder-level architecture) still holds; it is also, by this point,
     largely redundant with the far more detailed ADR 010 (Directory
     Structure), which is worth knowing if reconciling the two later. -->

- **Status:** Accepted
- **Date:** 2026-05-22


## 1. Context

From roadmap:
- Ingest → Store → Act is core loop [3](https://onedrive.live.com/personal/dbb2246f474badb7/_layouts/15/doc.aspx?resid=f0c738b4-91be-4c1a-9f2d-6840edce8236&cid=dbb2246f474badb7)  


## 2. Decision

> The system architecture will strictly follow the Ingest → Store → Act model.


## 3. Rationale

| Factor | Explanation |
|---|---|
| Conceptual clarity | Single mental model |
| Expandability | Each layer evolves independently |


## 4. Benefits

| Benefit | Impact |
|---|---|
| Clear architecture | Easy reasoning |
| Modular design | Scalable |


## 5. Trade-offs

| Area | Impact |
|---|---|
| Strict layering | Less flexibility |


## 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|---|---|---|
| Cross-layer operations | Complexity | Define boundaries |


## 7. Consequences

### ✅ Positive
- Unified architecture

### ❌ Negative
- Requires discipline


## 8. Implementation Notes

Mapping:

| Layer | Folder |
|---|---|
| Ingestion | 01_Ingestion |
| Processing | 02_Processing |
| Storage | 03_Database |
| Action | 04–05 |


## 9. Validation & Acceptance Criteria ✅

| Criteria | How to Verify |
|---|---|
| All components mapped | Architecture review |


## 10. Alternatives Considered

| Option | Why Rejected |
|---|---|
| Ad-hoc architecture | Not scalable |
