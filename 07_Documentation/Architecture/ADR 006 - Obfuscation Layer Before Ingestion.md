## ADR 006 - Data Obfuscation Layer

<!-- Numbering corrected 2026-07-19 — internal header previously read "ADR 005",
     out of sync with the filename. Filename is authoritative. -->

- **Status:** Accepted
- **Date:** 2026-05-22
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx

### 2. Decision

Obfuscation will act as the **earliest validation gate in the pipeline**.

- Obfuscation is applied AFTER parsing and canonical mapping.
- Obfuscation is NOT allowed to complete unless ALL validation rules pass.
- If any of the following conditions occur, the process MUST hard fail:
  - Unmapped values in any obfuscation target field
  - Invalid or unusable date values
  - NULL or invalid required identifiers (customer_id, vendor_id)
  - Structural inconsistencies (missing columns, duplicates)

No data will be inserted into:
- raw.*
- stg.*
- core.*

until obfuscation AND validation complete successfully.

Obfuscation is therefore both:
- a transformation layer
- a strict data quality enforcement gate

### 3. Rationale

| Factor | Explanation |
|--------|------------|
| Determinism | consistent mapping |
| Governance | tracked centrally |
| Debuggability | full visibility |

### 3A. Validation Responsibility (New)

All critical validation rules are executed inside the obfuscation layer.

Validation does NOT occur:
- in STAGING
- in CORE
- in database constraints

Validation MUST happen before any database interaction.

### 7. Consequences

#### ✅ Positive
- Fully auditable anonymization layer

#### ❌ Negative
- Requires metadata maintenance
