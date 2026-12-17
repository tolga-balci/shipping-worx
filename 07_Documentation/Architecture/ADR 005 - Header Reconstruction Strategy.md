## ADR-005 — Multi-Row Header Reconstruction
- **Status:** Accepted
- **Date:** 2026-05-22
- **Owner(s):** Tolga Balci
- **Scope:** Shipping-Worx

### 1. Context

Excel headers are split across rows.

### - Current situation:
- "IS" + "TIPI" → "IS TIPI"
- ERP formatting inconsistent

### - Pain points:
- Direct parsing fails
- Column matching unreliable

### - Constraints:
- Must handle split headers dynamically

### 2. Decision

Headers will be reconstructed by merging two rows before mapping.

### 3. Rationale

| Factor | Explanation |
|-------|------------|
| Simplicity | Standardizes input |
| Determinism | Consistent header output |
| Maintainability | Centralized logic |
| Debuggability | Clear transformation stage |

### 4. Benefits

| Benefit | Impact |
|--------|--------|
| Stable schema | Enables mapping |
| Robust ingestion | Handles ERP quirks |

### 5. Trade-offs

| Area | Impact |
|------|--------|
| Complexity shift | Added preprocessing |
| Code duplication | None |
| Flexibility loss | None |

### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|----------|------|-----------|
| Extra header rows | Wrong merge | Auto-detection logic |

### 7. Consequences

#### ✅ Positive
- Clean headers

#### ❌ Negative
- Preprocessing overhead

### 8. Implementation Notes

#### Folder Changes
- `utils/header_processor.py`