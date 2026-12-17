## ADR 002 - Unified Shipments Table

<!-- Numbering corrected 2026-07-19 — internal header previously read "ADR 001",
     out of sync with the filename. Filename is authoritative. See ADR_010 for
     the broader restructuring this correction was part of.
     Also corrected 2026-07-19: §2A referenced core.customers/core.vendors
     (plural) — actual schema uses core.customer/core.vendor (singular). -->

- **Status:** Accepted
- **Date:** 2026-05-22
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx



### 1. Context

We need to model shipments across Air and Ocean while ensuring clean separation between pipeline layers and business logic.

### - Current situation:
- Tables existed under a shared namespace (public).
- Relationships were implicitly based on string fields (e.g., vendor_name, customer_name).

### - Pain points:
- Ambiguous layer ownership
- Weak relationships (string-based joins)
- Risk of mixing ingestion and business tables

### - Constraints:
- Must use fully-qualified names
- Must align with layered architecture (RAW → STAGING → CORE → HISTORY → METADATA)


### 2. Decision

All shipments will be modeled in a unified business table:

```
core.shipments
```

Relationships will be defined **only in the core schema**, and future design will favor **ID-based relationships** instead of string-based joins.

### 2A. Relationship Model (New)

All relationships in the system must use ID-based keys:

- customer_id → core.customer.customer_id
- vendor_id → core.vendor.vendor_id

String fields (customer_name, vendor_name) are stored only for readability and must NOT be used for joins.

Relationships are only defined in the CORE layer.


### 3. Rationale (Why This Decision Was Chosen)

| Factor | Explanation |
|--||
| Simplicity | Single unified business table |
| Determinism | One source of truth |
| Maintainability | Clear separation from ingestion |
| Debuggability | Relationships isolated in one layer |
| Performance | Cleaner joins |



### 4. Benefits (What We Gain)

| Benefit | Impact |
|--|--|
| Clean model | Easier BI usage |
| Strong structure | Enables normalization |
| Future-proof | Supports ID-based joins |



### 5. Trade-offs (What We Accept)

| Area | Impact |
||--|
| Complexity shift | Need ID modeling later |
| Flexibility loss | None |
| Operational burden | Slight increase in design effort |



### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|-||--|
| Duplicate names | Broken joins | Move to ID-based keys |
| Missing relationships | Partial joins | Validate in ETL |



### 7. Consequences (System Impact)

#### ✅ Positive
- Strong data model
- Clean separation

#### ❌ Negative
- Requires ETL discipline



### 8. Implementation Notes

#### DB Changes
- Replace `tbl_shipments` with `core.shipments`
- Relationships only inside `core.*`
