-- =========================
-- STAGING SCHEMA
-- =========================

CREATE SCHEMA IF NOT EXISTS stg;

-- -------------------------
-- stg.shipments
-- -------------------------
CREATE TABLE IF NOT EXISTS stg.shipments (

    shipment_id TEXT NOT NULL,
    year INT NOT NULL,

    shipment_type TEXT NOT NULL,

    position_id TEXT,
    work_type_id TEXT,

    mbl_mawb_no TEXT,

    carrier_name TEXT,
    shipment_key TEXT,

    vendor_name TEXT,
    shipper_name TEXT,
    customer_name TEXT,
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

    file_name TEXT,
    file_datetime TIMESTAMP,
    parser_version TEXT,

    row_hash TEXT,

    created_at TIMESTAMP DEFAULT NOW()
);

-- Indexes (important for UPSERT step later)
CREATE INDEX IF NOT EXISTS ix_stg_shipments_key
ON stg.shipments (shipment_id, year);

CREATE INDEX IF NOT EXISTS ix_stg_shipments_hash
ON stg.shipments (row_hash);