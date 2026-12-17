# Shipping-Worx — Data Dictionary

- **Status:** Superseded by ADR_002 (Unified Shipments Table), ADR_009 (Ingest → Store → Act Architecture), and ADR_012 (ID-Based Relationships for Core Entities)
- **Superseded:** 2026-07-19

> **Note:** This document's "Core Entities" model (§3 — Purchase Order, Item, Shipment, Booking, Container as separate first-class entities) does not reflect where the schema actually landed: a single `core.shipments` table per ADR_002, with `core.customer`/`core.vendor` dimension tables per ADR_012. Do not build against the entity model in §3/§4.
>
> §5 and §6 — the Turkish-source-column-to-canonical-field mappings — remain accurate and are still in active use via `HEADER_ALIAS_MAP` in `transform_engine.py`. This document is kept for that reference value, not as a current architectural description.

## 1. Purpose

This document defines the **canonical data model** used in Shipping-Worx for:

- Data ingestion (Excel / EDI / ERP outputs)
- Data transformation (ETL layer)
- Database storage (PostgreSQL / Dataverse)
- Reporting (Power BI)

It standardizes:
- Entity definitions
- Field meanings
- Data grain
- Source mappings

## 2. Data Grain (CRITICAL)

> **One row = shipment details per item per purchase order**

### Key Properties

| Attribute | Description |
|---|---|
| Granularity | Item-level within a shipment |
| Multiplicity | Multiple rows per shipment |
| Key identifiers | Purchase Order Number, Shipment Key, Container ID |
| Time fields | Multiple timestamps per shipment (Published, Updated, EDI315) |

## 3. Core Entities

### Overview

| Entity | Description |
|---|---|
| Purchase Order | Order reference for goods |
| Item | SKU-level details within PO |
| Shipment | Movement of goods |
| Booking | Planned shipment request |
| Container | Physical transport unit |
| Vendor | Supplier |
| Customer | Receiver |
| Carrier | Transport provider |

## 4. Entity-Level Attributes

### 4.1 Purchase Order & Item

| Field | Description |
|---|---|
| purchase_order_number | Unique PO identifier |
| item_number | SKU |
| color_code | Product color |
| size_code | Product size |
| units_ordered | Quantity ordered |

### 4.2 Shipment

| Field | Description |
|---|---|
| shipment_key | Unique shipment identifier |
| shipment_status | Status of shipment |
| shipment_freight_type | Mode category |
| shipment_mode | Ocean / Air |
| shipped_units | Actual shipped quantity |
| shipped_volume | Volume |
| shipped_weight | Weight |

### 4.3 Dates (Shipment Lifecycle)

| Field | Description |
|---|---|
| est_cargo_receipt_date_from_booking | Planned receipt |
| cargo_receipt_date | Actual receipt |
| cargo_receipt_updated_date | Updated receipt |
| carrier_so_request_date | Request date |
| carrier_so_release_date | Release date |

### 4.4 Booking

| Field | Description |
|---|---|
| booking_key | Booking identifier |
| booking_vendor_name | Primary vendor |
| booking_subvendor_name | Sub-vendor |
| booking_status | Booking status |
| booking_created_date | Created |
| booking_sent_date | Sent |
| booking_confirm_date | Confirmed |
| booked_units | Planned qty |
| booked_volume | Planned volume |
| booked_weight | Planned weight |

### 4.5 Logistics & Transport

| Field | Description |
|---|---|
| feeder_load_port | Origin port |
| feeder_origin_etd | Departure |
| discharge_port | Destination port |
| final_destination | Final location |
| transshipment_port | Intermediate hub |

### 4.6 Carrier (Mother Vessel / Air Equivalent)

| Field | Description |
|---|---|
| mother_carrier_name | Carrier name |
| mother_vessel_name | Vessel |
| mother_voyage_no | Voyage number |
| published_mother_etd | Planned departure |
| updated_mother_etd | Updated |
| edi315_mother_etd | EDI feed |

### 4.7 Container

| Field | Description |
|---|---|
| container_id | Container number |
| container_type | Type |
| 20_ft_container | Count |
| 40_ft_container | Count |

### 4.8 Documents

| Field | Description |
|---|---|
| master_bl | Master bill |
| house_bl | House bill |
| commercial_invoice_number | Invoice |
| vendor_document_submission_date | Vendor submission |
| fcr_released_date | FCR release |

## 5. Source Data Inputs

### 5.1 Ocean Shipment Excel Fields

| Field | Description |
|---|---|
| Pozisyon No | Position ID |
| Yük No | Shipment ID |
| İş Tipi | Operation type |
| Hat Adı | Carrier |
| Yükleme Gemisi | Vessel |
| Sefer No | Voyage |
| Kalkış Tarihi | Departure |
| Varış Limanı | Destination port |
| 20' K.Ad. | 20ft containers |
| 40' K.Ad. | 40ft containers |
| Konteyner Tipi | Container type |

### 5.2 Air Shipment Excel Fields

| Field | Description |
|---|---|
| Master AWB No | Airway bill |
| Havayolu Firması | Airline |
| Sefer Tarihi | Flight date |
| Varış Tarihi | Arrival |
| Çıkış Limanı | Origin |
| Varış Limanı | Destination |

## 6. Canonical Mapping (Ocean vs Air)

### Example Mappings

| Canonical Field | Ocean Source | Air Source |
|---|---|---|
| shipment_key | KARŞI POZ NO | KARŞI YÜK NO |
| feeder_load_port | YÜKLEME LİMANI | ÇIKIŞ LİMANI |
| mother_carrier_name | HAT ADI | HAVAYOLU FİRMASI |
| master_bl | MB/L NO | MAWB NO |

## 7. Data Rules & Assumptions

| Rule | Description |
|---|---|
| Missing values | Stored as NULL |
| Non-mappable fields | Left blank |
| Shipment aggregation | Required (avoid double counting) |
| Booked vs shipped | Must be preserved separately |

## 8. Observations (From Initial Analysis)

| Observation | Impact |
|---|---|
| Multi-region flows | Requires normalization |
| Shipment duplication risk | Requires aggregation logic |
| Booking vs shipment differences | Reflect operational reality |

## 9. Usage in Architecture

| Layer | Role |
|---|---|
| 01_Ingestion | Raw Excel input |
| 02_Processing | Mapping + normalization |
| 03_Database | Canonical schema |
| 05_PowerPlatform | Reporting |

## 10. Next Evolution (Planned)

- Introduce **canonical unified shipments table** — ✅ done, see ADR_002
- Normalize **vendor / customer dimension tables** — ✅ done, `core.customer`/`core.vendor` per ADR_012
- Implement **schema validation layer in ETL** — ✅ done, `transform_engine.py` validation gate per ADR_006
- Add **data quality checks (completeness, uniqueness)** — ongoing
