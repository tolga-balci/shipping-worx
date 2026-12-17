## ADR-004 — Versioned Multi-Parser Strategy
- **Status:** Accepted
- **Date:** 2026-05-22
- **Owner(s):** Tolga Balci
- **Scope:** Shipping-Worx

### 1. Context

Air and Ocean Excel formats differ but are internally consistent.

### - Current situation:
- Headers differ between Air and Ocean
- ERP formats may change

### - Pain points:
- One generic parser becomes complex
- Changes risk breaking pipeline

### - Constraints:
- Must handle future format changes

### 2. Decision

Separate versioned parsers will be used:
- `parse_air_v1`
- `parse_ocean_v1`

### 3. Rationale (Why This Decision Was Chosen)

| Factor | Explanation |
|-------|------------|
| Simplicity | Each parser handles one format |
| Determinism | Predictable processing |
| Maintainability | Easy to evolve versions |
| Debuggability | Isolate issues by parser |

### 4. Benefits (What We Gain)

| Benefit | Impact |
|--------|--------|
| Isolation | Changes do not break other flow |
| Extensibility | Add new versions easily |
| Clarity | Easier debugging |

### 5. Trade-offs (What We Accept)

| Area | Impact |
|------|--------|
| Complexity shift | More files |
| Code duplication | Minor |
| Flexibility loss | None |
| Operational burden | Medium |

### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|----------|------|-----------|
| Unexpected format | Parser fails | Add v2 parser |
| Mixed formats | Incorrect mapping | Detect before parsing |

### 7. Consequences (System Impact)

#### ✅ Positive
- Highly maintainable ETL

#### ❌ Negative
- More parser files

### 8. Implementation Notes

#### Folder Changes
- `02_Processing/Parsers`