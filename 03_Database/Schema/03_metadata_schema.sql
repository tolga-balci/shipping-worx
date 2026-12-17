-- =========================
-- METADATA SCHEMA
-- =========================

CREATE SCHEMA IF NOT EXISTS metadata;

-- -------------------------
-- metadata.etl_runs
-- -------------------------
CREATE TABLE IF NOT EXISTS metadata.etl_runs (
    run_id BIGSERIAL PRIMARY KEY,

    run_start_ts TIMESTAMP DEFAULT NOW(),
    run_end_ts TIMESTAMP,

    status TEXT, -- RUNNING, SUCCESS, FAILED

    initiated_by TEXT,
    notes TEXT
);

-- -------------------------
-- metadata.etl_files
-- -------------------------
CREATE TABLE IF NOT EXISTS metadata.etl_files (
    file_id BIGSERIAL PRIMARY KEY,

    run_id BIGINT REFERENCES metadata.etl_runs(run_id),

    file_name TEXT,  -- UNIQUE dropped 2026-09-29: no real business rule requires a filename to be loaded only once ever; delete-then-insert (decision #9 in the fact-table design draft) already expects legitimate re-runs, and this constraint only ever blocked the audit log, never the data itself.
    file_datetime TIMESTAMP,
    shipment_type TEXT,

    status TEXT, -- DISCOVERED, PROCESSED, FAILED

    row_count INT,
    processed_at TIMESTAMP,

    error_message TEXT
);

-- -------------------------
-- metadata.mapping_registry
-- -------------------------
CREATE TABLE IF NOT EXISTS metadata.mapping_registry (
    mapping_id BIGSERIAL PRIMARY KEY,

    mapping_name TEXT,
    mapping_type TEXT, -- canonical, obfuscation

    version TEXT,
    source_path TEXT,

    created_at TIMESTAMP DEFAULT NOW(),
    active BOOLEAN DEFAULT TRUE
);

-- -------------------------
-- metadata.unmapped_values
-- -------------------------
CREATE TABLE IF NOT EXISTS metadata.unmapped_values (
    unmapped_id BIGSERIAL PRIMARY KEY,

    field_name TEXT,
    original_value TEXT,

    first_seen TIMESTAMP DEFAULT NOW(),
    last_seen TIMESTAMP DEFAULT NOW(),

    occurrence_count INT DEFAULT 1,

    status TEXT DEFAULT 'OPEN'
);

-- -------------------------
-- metadata.etl_steps
-- -------------------------
CREATE TABLE IF NOT EXISTS metadata.etl_steps (
    step_id BIGSERIAL PRIMARY KEY,

    run_id BIGINT REFERENCES metadata.etl_runs(run_id),

    step_name TEXT,
    status TEXT,

    started_at TIMESTAMP DEFAULT NOW(),
    finished_at TIMESTAMP,

    details JSONB,
    error_message TEXT
);

-- -------------------------
-- metadata.data_lineage
-- -------------------------
CREATE TABLE IF NOT EXISTS metadata.data_lineage (
    lineage_id BIGSERIAL PRIMARY KEY,

    run_id BIGINT REFERENCES metadata.etl_runs(run_id),

    source_system TEXT,
    source_file TEXT,

    target_schema TEXT,
    target_table TEXT,

    transformation TEXT,

    created_at TIMESTAMP DEFAULT NOW()
);
