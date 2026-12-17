## ADR 012 - ID-Based Relationships for Core Entities (customer_id, vendor_id)

<!-- Numbering corrected 2026-07-19 — internal header previously read "ADR 007",
     out of sync with the filename. Filename is authoritative. The four
     cross-references below were also updated: they used the same old
     numbering scheme consistently (ADR 001/002/005/006 → correct
     ADR 002/003/006/007 per filename), which confirms the drift was a
     one-time renumbering of filenames that was never propagated into any
     internal text.

     Also corrected 2026-07-19: every reference to core.customers/core.vendors
     (plural) changed to core.customer/core.vendor (singular), matching the
     actual schema. The reference SQL query in §8 had two independent bugs,
     both fixed: `h.company_id` should be `h.customer_id` (no such column as
     company_id was ever defined by this ADR), and the vendor join compared
     `v.vendor_name = v.vendor_id` — both sides referencing the same table
     alias, which can never validly join two different tables. Corrected to
     `h.vendor_id = v.vendor_id`, matching the customer join's pattern. -->

<!-- SUPERSEDED 2026-08-06 — see ADR 014 (Shipper/Consignee Terminology and
     Schema Rename). On 2026-08-06, core.customer/core.vendor and every
     customer_id/vendor_id column, across all 11 tables, were renamed to
     core.consignee/core.shipper and consignee_id/shipper_id respectively —
     a straight rename, not a schema redesign, executed as a single atomic
     transaction after a backup and disposable-container restore test, and
     independently verified afterward. Every table name, column name, and
     example SQL query below (§1, §2, §2A, §6, §8) is now factually wrong as
     literal current-state description. The DECISION itself — surrogate ID
     keys instead of text-based joins — remains fully valid and unchanged;
     only the specific names it uses are stale. Kept here for historical
     record rather than rewritten in place, per this project's established
     amendment style; see ADR 014 for the current names and the reasoning
     behind them. -->

- **Status:** Superseded by ADR 014 (naming only — the ID-based-relationship
  decision itself remains Accepted)
- **Date:** 2026-05-22
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx


### 1. Context

The current data model uses text-based relationships (e.g., `customer_name`, `vendor_name`) to link shipments with business entities.

### - Current situation:
- `core.shipments` contains:
  - `customer_name`
  - `vendor_name`
- `core.customer` and `core.vendor` exist as dimension-like tables
- Relationships are implicit and string-based

### - Pain points:
- Names are not stable keys (typos, duplicates, formatting differences)
- Obfuscation can break relationships
- Joins are inconsistent and error-prone
- Data integrity cannot be guaranteed

### - Constraints:
- Must align with ADR 002 (Unified Shipments Table)
- Must integrate with ADR 007 (Layered Architecture)
- Must support obfuscation layer (ADR 006)
- Must remain compatible with incremental ETL (ADR 003)


### 2. Decision

Core business relationships will be based on **surrogate ID keys**:

- `core.customer.customer_id` → primary key
- `core.vendor.vendor_id` → primary key

`core.shipments` will replace string-based relationships with:

- `customer_id`
- `vendor_id`

Text fields (e.g., `customer_name`, `vendor_name`) may still be stored for readability but will NOT be used for joins.

### 2A. Data Type Enforcement (New)

All ID-based relationship fields must use consistent numeric types:

- customer_id → INT
- vendor_id → INT

This applies across:
- core.*
- history.*
- stg.*

No type casting is allowed during joins.


### 3. Rationale (Why This Decision Was Chosen)

| Factor | Explanation |
|--------|------------|
| Simplicity | Clean joins based on numeric/string IDs |
| Determinism | IDs guarantee consistent relationships |
| Maintainability | Changes in names do not break relationships |
| Debuggability | Easier to trace relationships |
| Performance | Faster joins vs TEXT columns |


### 4. Benefits (What We Gain)

| Benefit | Impact |
|--------|--------|
| Strong relational integrity | Reliable joins across tables |
| Obfuscation compatibility | IDs remain stable even if names change |
| Data consistency | Prevents duplicate or mismatched entities |
| BI readiness | Enables clean star schema models |


### 5. Trade-offs (What We Accept)

| Area | Impact |
|------|--------|
| Complexity shift | Requires entity resolution logic in ETL |
| Code duplication | Minimal mapping logic introduced |
| Flexibility loss | Slight loss of "free-text join" flexibility |
| Operational burden | Must maintain dimension tables |


### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|----------|------|-----------|
| New customer not in `core.customer` | Missing relationship | Insert new record during ETL |
| Multiple similar names | Duplicate entities | Deduplicate during mapping |
| Obfuscation mismatch | Broken mapping | Use deterministic mapping tables |
| Null relationships | Incomplete joins | Allow NULL or fallback handling |


### 7. Consequences (System Impact)

#### ✅ Positive
- Stronger database design
- Predictable joins
- Stable analytics layer

#### ❌ Negative
- Slightly more complex ETL logic (entity lookup/creation)


### 8. Implementation Notes

#### DB Changes

- `core.customer`
  - Add / confirm:
    ```
    customer_id PRIMARY KEY
    customer_name
    ```

- `core.vendor`
  - Add / confirm:
    ```
    vendor_id PRIMARY KEY
    vendor_name
    ```

- `core.shipments`
  - Replace:
    ```
    customer_name → customer_id
    vendor_name → vendor_id
    ```
  - Optional:
    keep original names for readability:
    ```
    customer_name (non-key)
    vendor_name (non-key)
    ```


#### ETL Changes

- During STAGING → CORE:
  - Resolve `customer_name` → `customer_id`
  - Resolve `vendor_name` → `vendor_id`


#### Query Standard (MANDATORY)

All joins must use ID-based relationships:

```sql
SELECT 
h.feeder_load_port,
c.customer_name_proper,
v.vendor_name
FROM history.shipments_archive h

LEFT JOIN core.customer c
ON h.customer_id = c.customer_id

LEFT JOIN core.vendor v
ON h.vendor_id = v.vendor_id;
```

