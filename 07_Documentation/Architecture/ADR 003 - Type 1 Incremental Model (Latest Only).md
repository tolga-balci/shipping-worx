## ADR 003 - Type 1 Incremental Model (Latest Only)

<!-- Numbering corrected 2026-07-19 — internal header previously read "ADR 002",
     out of sync with the filename. Filename is authoritative. -->

- **Status:** Accepted
- **Date:** 2026-05-22
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx


### 1. Context

We must maintain current-state shipment data while preserving historical data separately.


### 2. Decision

- `core.shipments` → stores only the latest record per `(shipment_id, year)`
- `raw.shipments` → stores full ingestion history
- `history.shipments_archive` → stores curated historical dataset for reporting

### 2A. Historical Dataset Separation (New)

Historical data used for reporting and comparison is stored separately:

- history.shipments_archive

This dataset:
- is read-only
- is already validated and trusted
- does not participate in incremental updates

The CORE layer remains strictly "latest state only".


### 3. Rationale

| Factor | Explanation |
|--------|------------|
| Determinism | core = current truth |
| Separation | history stored outside core |
| Maintainability | avoids mixing states |


### 4. Benefits

| Benefit | Impact |
|--------|--------|
| Clean business dataset | core remains reliable |
| Full history retained | via raw + history |
| Clear usage boundaries | analysts query correctly |


### 5. Trade-offs

| Area | Impact |
|------|--------|
| Complexity | extra schema |
| Duplication | history stored separately |


### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|----------|------|-----------|
| Analyst queries history as current | wrong conclusions | educate + restrict |
| Late-arriving files | outdated overwrite | use file_datetime |


### 7. Consequences

#### ✅ Positive
- Stable reporting
- Historical analysis enabled

#### ❌ Negative
- Requires discipline in querying


### 8. Implementation Notes

#### DB Changes
- `core.shipments` → current truth
- `history.shipments_archive` → reporting dataset
