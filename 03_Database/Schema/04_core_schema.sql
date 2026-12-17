-- =====================================
-- CORE SCHEMA (BUSINESS LAYER)
-- =====================================

CREATE SCHEMA IF NOT EXISTS core;

-- =====================================
-- 1. core.customers
-- =====================================
CREATE TABLE core.customers (
    customer_id BIGSERIAL PRIMARY KEY,

    customer_name TEXT NOT NULL UNIQUE,

    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX ix_core_customers_name
ON core.customers (customer_name);

-- =====================================
-- 2. core.vendors
-- =====================================
CREATE TABLE core.vendors (
    vendor_id BIGSERIAL PRIMARY KEY,

    vendor_name TEXT NOT NULL UNIQUE,

    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX ix_core_vendors_name
ON core.vendors (vendor_name);

-- =====================================
-- 3. core.shipments (MAIN TABLE)
-- =====================================
CREATE TABLE core.shipments (

    shipment_id TEXT NOT NULL,
    year INT NOT NULL,

    shipment_type TEXT NOT NULL,

    position_id TEXT,
    work_type_id TEXT,

    mbl_mawb_no TEXT,

    carrier_name TEXT,

    -- ✅ ID-BASED RELATIONSHIPS (ADR 007)
    customer_id BIGINT,
    vendor_id BIGINT,

    -- Optional: keep readable fields (NOT for joins)
    customer_name TEXT,
    vendor_name TEXT,

    shipment_key TEXT, -- related shipment (self-reference logical)

    shipper_name TEXT,
    consignee_name TEXT,

    sales_rep_name TEXT,
    customer_rep_name TEXT,

    port_of_loading TEXT,
    port_of_discharge TEXT,
    final_destination TEXT,

    departure_date DATE,
    arrival_date DATE,

    teu NUMERIC,
    container_20_count INT,
    container_40_count INT,

    status_name TEXT,

    file_datetime TIMESTAMP,

    row_hash TEXT,

    last_updated TIMESTAMP DEFAULT NOW(),

    -- ✅ PRIMARY KEY (ADR 002)
    PRIMARY KEY (shipment_id, year)
);

-- =====================================
-- INDEXES (CRITICAL FOR PERFORMANCE)
-- =====================================

CREATE INDEX ix_core_shipments_customer
ON core.shipments (customer_id);

CREATE INDEX ix_core_shipments_vendor
ON core.shipments (vendor_id);

CREATE INDEX ix_core_shipments_type
ON core.shipments (shipment_type);

CREATE INDEX ix_core_shipments_datetime
ON core.shipments (file_datetime);

CREATE INDEX ix_core_shipments_hash
ON core.shipments (row_hash);