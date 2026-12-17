-- =========================
-- RAW SCHEMA
-- =========================

CREATE SCHEMA IF NOT EXISTS raw;
-- -------------------------
-- raw.shipments
-- -------------------------
CREATE TABLE IF NOT EXISTS raw.shipments (
    raw_id BIGSERIAL PRIMARY KEY,

    file_name TEXT NOT NULL,
    file_datetime TIMESTAMP,
    shipment_type TEXT,

    row_number INT,

    raw_data JSONB NOT NULL,

    ingestion_timestamp TIMESTAMP DEFAULT NOW()
);

-- Indexes
CREATE INDEX IF NOT EXISTS ix_raw_shipments_file_name
ON raw.shipments (file_name);

CREATE INDEX IF NOT EXISTS ix_raw_shipments_datetime
ON raw.shipments (file_datetime);
