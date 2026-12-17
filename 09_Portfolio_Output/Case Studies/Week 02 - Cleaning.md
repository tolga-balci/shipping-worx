# Week 02 — Excel Cleaning, Canonical Mapping, and Validation Gate

---

## 🎯 Objective

Build a robust ingestion engine that converts inconsistent ERP Excel exports into a **clean, standardized dataset ready for database ingestion**.

---

## 🧠 Core Problem

ERP exports are inconsistent:

- Multi-row headers
- Different structures for Air vs Ocean
- Missing or misaligned fields
- No reliable schema

Without normalization:

- Mapping breaks
- Incremental processing fails
- Data integrity cannot be guaranteed

---

## ✅ Solution Implemented

### 1. Header Reconstruction

Multi-row headers were merged into a single canonical structure.

Example:

Row 4: IS
Row 5: TIPI
→ IS TIPI

---

### 2. Canonical Mapping

Ocean and Air columns mapped using:


Ocean-Air Columns.csv

Result:

- Single consistent column structure
- Mode-independent dataset

---

### 3. Parser Strategy

Separate parsers:

- `parse_air_v1`
- `parse_ocean_v1`

Ensures:

- Simpler logic
- Controlled evolution
- Debug isolation

---

## 🔄 Critical Evolution (After Initial Implementation)

### ❗ Obfuscation Became the Validation Gate

Originally:
- Obfuscation = transformation

Now:
- Obfuscation = **validation + transformation**
- Earliest failure point in pipeline

---

## 🚨 Final Ingestion Rule

> **If any issue exists, ingestion must fail immediately.**

### Hard-Failure Conditions

- Unmapped values in obfuscation fields
- Invalid or missing customer/vendor IDs
- Unusable date values
- Duplicate shipment keys
- Missing required fields

---

## ✅ Resulting Architecture


Parser → Mapping → Obfuscation + Validation → Database

---

## 📊 Outcome

| Area | Result |
|------|--------|
| Data consistency | ✅ Stable |
| Schema reliability | ✅ High |
| Error handling | ✅ Deterministic |
| Data quality | ✅ Enforced upstream |

---

## 🧠 Key Insight

> Data quality should be enforced **before ingestion — not corrected after.**

---

## 🚀 Next Step

Implement:

- Raw ingestion layer (`raw.shipments`)
- Staging transformation layer (`stg.shipments`)
- Core business model (`core.shipments`)