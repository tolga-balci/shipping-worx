-- =========================
-- FACT SCHEMA
-- =========================
-- Reflects the live DDL as executed by hand in pgAdmin (2026-09-28/29).
-- Committed retroactively to close the tracked-DDL gap flagged in
-- claude/fact-ocean-fcl-lcl-design-draft.md Sections 7/9 -- until now
-- this schema was the only one (raw/stg/metadata/core all have files)
-- with no git-tracked source. Pulled via `pg_dump --schema-only
-- --schema=fact` against the live database and reformatted to match
-- this project's existing schema-file style; verified column-for-
-- column, constraint-for-constraint against the raw pg_dump output
-- before being committed. Grants (mcp_reader, tolga) are run by hand
-- in pgAdmin, not tracked here -- see the design doc Section 7 for
-- the exact statements, same convention as every other schema file
-- in this directory.

CREATE SCHEMA IF NOT EXISTS fact;

-- -------------------------
-- fact.ocean_fcl_shipments
-- -------------------------
CREATE TABLE IF NOT EXISTS fact.ocean_fcl_shipments (
    cargo_id                    INTEGER NOT NULL,
    position_id                 INTEGER NOT NULL,
    job_type_id                 INTEGER NOT NULL,
    operations_group_code       VARCHAR NOT NULL,
    operations_branch_code      VARCHAR NOT NULL,
    account_manager_id          INTEGER,
    support_manager_id          INTEGER,
    mother_carrier_code         VARCHAR(4),
    mother_vessel_name          VARCHAR,
    mother_voyage_no            VARCHAR,
    shipment_key                VARCHAR,
    booking_date                TIMESTAMP NOT NULL,
    feeder_sail_date            TIMESTAMP,
    company_to_invoice_id       INTEGER,
    shipper_id                  INTEGER NOT NULL,
    customer_id                 INTEGER,
    consignee_id                INTEGER NOT NULL,
    load_port_agent_code        VARCHAR(4),
    discharge_port_agent_code   VARCHAR(4),
    feeder_load_port            INTEGER NOT NULL,
    discharge_port               INTEGER NOT NULL,
    final_destination            INTEGER NOT NULL,
    status_code_id               INTEGER NOT NULL,
    master_bl_no                 VARCHAR,
    source_manifest_timestamp    TIMESTAMP NOT NULL,
    transshipment_port           INTEGER NOT NULL,
    shipment_id                  BIGINT NOT NULL,
    container_type                VARCHAR NOT NULL,
    container_code                NUMERIC(4,0) NOT NULL,
    -- Derived from container_code's leading digit ("2" -> 20FT,
    -- "4" -> 40FT) -- see ADR 017 Section 1 and design doc decision #7.
    container_size VARCHAR(4) GENERATED ALWAYS AS (
        CASE LEFT(container_code::TEXT, 1)
            WHEN '2' THEN '20FT'
            WHEN '4' THEN '40FT'
        END
    ) STORED,
    container_count               INTEGER NOT NULL,  -- never fractional -- decision #10

    CONSTRAINT ocean_fcl_shipments_pkey PRIMARY KEY (shipment_id, container_code)
);

-- -------------------------
-- fact.ocean_lcl_shipments
-- -------------------------
CREATE TABLE IF NOT EXISTS fact.ocean_lcl_shipments (
    lcl_shipment_id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cargo_id                     INTEGER NOT NULL,
    position_id                  INTEGER NOT NULL,
    job_type_id                  INTEGER NOT NULL,
    operations_group_code        VARCHAR NOT NULL,
    operations_branch_code       VARCHAR NOT NULL,
    account_manager_id           INTEGER,
    support_manager_id           INTEGER,
    mother_carrier_code          VARCHAR(4),
    mother_vessel_name           VARCHAR,
    mother_voyage_no             VARCHAR,
    shipment_key                 VARCHAR,
    booking_date                 TIMESTAMP NOT NULL,
    feeder_sail_date             TIMESTAMP,
    company_to_invoice_id        INTEGER,
    shipper_id                   INTEGER NOT NULL,
    customer_id                  INTEGER,
    consignee_id                 INTEGER NOT NULL,
    load_port_agent_code         VARCHAR(4),
    discharge_port_agent_code    VARCHAR(4),
    feeder_load_port             INTEGER NOT NULL,
    discharge_port                INTEGER NOT NULL,
    final_destination             INTEGER NOT NULL,
    status_code_id                INTEGER NOT NULL,
    master_bl_no                  VARCHAR,
    source_manifest_timestamp     TIMESTAMP NOT NULL,
    transshipment_port            INTEGER NOT NULL,
    shipment_id                   BIGINT NOT NULL,
    -- NULL container_type/container_code = no-visibility row (decision #7)
    container_type                 VARCHAR,
    container_code                 NUMERIC(4,0),
    container_size VARCHAR(4) GENERATED ALWAYS AS (
        CASE LEFT(container_code::TEXT, 1)
            WHEN '2' THEN '20FT'
            WHEN '4' THEN '40FT'
        END
    ) STORED,
    container_count                NUMERIC(5,3) NOT NULL,  -- fractional, e.g. 0.34 -- decision #10
    shipment_volume_cbm            NUMERIC(8,3)             -- decoy CBM, LCL rows only -- decision #3
);

-- Two business rules replace a plain UNIQUE(shipment_id, container_code),
-- since container_code can legitimately be NULL for no-visibility rows
-- (decision #1, design doc Section 3):
CREATE UNIQUE INDEX IF NOT EXISTS ux_ocean_lcl_shipment_container
    ON fact.ocean_lcl_shipments (shipment_id, container_code)
    WHERE container_code IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS ux_ocean_lcl_shipment_novis
    ON fact.ocean_lcl_shipments (shipment_id)
    WHERE container_code IS NULL;

-- -------------------------
-- Foreign keys -- fact.ocean_fcl_shipments
-- -------------------------
ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT fk_fcl_operations_group
    FOREIGN KEY (operations_group_code, operations_branch_code)
    REFERENCES core.operations_group (operations_group_code, branch_code);  -- composite FK -- decision #11

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_account_manager_id_fkey
    FOREIGN KEY (account_manager_id) REFERENCES core.staff (staff_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_company_to_invoice_id_fkey
    FOREIGN KEY (company_to_invoice_id) REFERENCES core.shipper (shipper_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_consignee_id_fkey
    FOREIGN KEY (consignee_id) REFERENCES core.consignee (consignee_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_container_type_fkey
    FOREIGN KEY (container_type) REFERENCES core.container_type (container_type_code);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_customer_id_fkey
    FOREIGN KEY (customer_id) REFERENCES core.shipper (shipper_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_discharge_port_agent_code_fkey
    FOREIGN KEY (discharge_port_agent_code) REFERENCES core.carrier (carrier_code);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_discharge_port_fkey
    FOREIGN KEY (discharge_port) REFERENCES core.location (location_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_feeder_load_port_fkey
    FOREIGN KEY (feeder_load_port) REFERENCES core.location (location_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_final_destination_fkey
    FOREIGN KEY (final_destination) REFERENCES core.location (location_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_job_type_id_fkey
    FOREIGN KEY (job_type_id) REFERENCES core.job_type (job_type_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_load_port_agent_code_fkey
    FOREIGN KEY (load_port_agent_code) REFERENCES core.carrier (carrier_code);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_mother_carrier_code_fkey
    FOREIGN KEY (mother_carrier_code) REFERENCES core.carrier (carrier_code);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_shipper_id_fkey
    FOREIGN KEY (shipper_id) REFERENCES core.shipper (shipper_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_status_code_id_fkey
    FOREIGN KEY (status_code_id) REFERENCES core.cargo_status (status_code_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_support_manager_id_fkey
    FOREIGN KEY (support_manager_id) REFERENCES core.staff (staff_id);

ALTER TABLE fact.ocean_fcl_shipments
    ADD CONSTRAINT ocean_fcl_shipments_transshipment_port_fkey
    FOREIGN KEY (transshipment_port) REFERENCES core.location (location_id);

-- -------------------------
-- Foreign keys -- fact.ocean_lcl_shipments
-- -------------------------
ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT fk_lcl_operations_group
    FOREIGN KEY (operations_group_code, operations_branch_code)
    REFERENCES core.operations_group (operations_group_code, branch_code);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_account_manager_id_fkey
    FOREIGN KEY (account_manager_id) REFERENCES core.staff (staff_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_company_to_invoice_id_fkey
    FOREIGN KEY (company_to_invoice_id) REFERENCES core.shipper (shipper_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_consignee_id_fkey
    FOREIGN KEY (consignee_id) REFERENCES core.consignee (consignee_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_container_type_fkey
    FOREIGN KEY (container_type) REFERENCES core.container_type (container_type_code);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_customer_id_fkey
    FOREIGN KEY (customer_id) REFERENCES core.shipper (shipper_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_discharge_port_agent_code_fkey
    FOREIGN KEY (discharge_port_agent_code) REFERENCES core.carrier (carrier_code);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_discharge_port_fkey
    FOREIGN KEY (discharge_port) REFERENCES core.location (location_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_feeder_load_port_fkey
    FOREIGN KEY (feeder_load_port) REFERENCES core.location (location_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_final_destination_fkey
    FOREIGN KEY (final_destination) REFERENCES core.location (location_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_job_type_id_fkey
    FOREIGN KEY (job_type_id) REFERENCES core.job_type (job_type_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_load_port_agent_code_fkey
    FOREIGN KEY (load_port_agent_code) REFERENCES core.carrier (carrier_code);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_mother_carrier_code_fkey
    FOREIGN KEY (mother_carrier_code) REFERENCES core.carrier (carrier_code);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_shipper_id_fkey
    FOREIGN KEY (shipper_id) REFERENCES core.shipper (shipper_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_status_code_id_fkey
    FOREIGN KEY (status_code_id) REFERENCES core.cargo_status (status_code_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_support_manager_id_fkey
    FOREIGN KEY (support_manager_id) REFERENCES core.staff (staff_id);

ALTER TABLE fact.ocean_lcl_shipments
    ADD CONSTRAINT ocean_lcl_shipments_transshipment_port_fkey
    FOREIGN KEY (transshipment_port) REFERENCES core.location (location_id);

-- -------------------------
-- fact.air_shipments
-- -------------------------
-- Added 2026-09-30 to close out Phase 1 (ADR 015) for Air, mirroring
-- the Ocean fact tables above. Air has no container-split concept, so
-- this is a single table, one row per shipment_id -- no FCL/LCL split.
-- gross_weight_kg / piece_count are NULL-only for now: the source ERP
-- carries no weight or piece-count field for air shipments in this
-- pipeline (AIR_FLOAT_COLS is empty in config.py); confirmed with
-- Tolga 2026-09-30 rather than assumed. See
-- claude/fact-air-shipments-design-draft.md for the full decision
-- record, including why status_code_id is nullable here but NOT NULL
-- on the ocean tables (real data), and why source_manifest_timestamp
-- is renamed at load time rather than in the obfuscation conversion
-- table.

CREATE TABLE IF NOT EXISTS fact.air_shipments (
    cargo_id                   INTEGER NOT NULL,
    position_id                INTEGER NOT NULL,
    job_type_id                INTEGER NOT NULL,
    operations_group_code      VARCHAR NOT NULL,
    operations_branch_code     VARCHAR NOT NULL,
    account_manager_id         INTEGER,
    support_manager_id         INTEGER,
    master_awb_no               VARCHAR,
    mother_carrier_code        VARCHAR(4),
    flight_number               VARCHAR,
    shipment_key                VARCHAR,
    booking_date                 TIMESTAMP NOT NULL,
    departure_date                TIMESTAMP NOT NULL,
    arrival_date                  TIMESTAMP,
    company_to_invoice_id        INTEGER,
    shipper_id                   INTEGER NOT NULL,
    customer_id                   INTEGER,
    consignee_id                  INTEGER NOT NULL,
    departure_airport             INTEGER NOT NULL,
    arrival_airport                INTEGER NOT NULL,
    status_code_id                 INTEGER,
    source_manifest_timestamp      TIMESTAMP NOT NULL,
    gross_weight_kg                NUMERIC(10,2),
    piece_count                     INTEGER,
    shipment_id                     BIGINT NOT NULL,
    CONSTRAINT air_shipments_pkey PRIMARY KEY (shipment_id)
);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT fk_air_operations_group
    FOREIGN KEY (operations_group_code, operations_branch_code)
    REFERENCES core.operations_group (operations_group_code, branch_code);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_job_type_id_fkey
    FOREIGN KEY (job_type_id) REFERENCES core.job_type (job_type_id);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_account_manager_id_fkey
    FOREIGN KEY (account_manager_id) REFERENCES core.staff (staff_id);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_support_manager_id_fkey
    FOREIGN KEY (support_manager_id) REFERENCES core.staff (staff_id);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_mother_carrier_code_fkey
    FOREIGN KEY (mother_carrier_code) REFERENCES core.carrier (carrier_code);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_company_to_invoice_id_fkey
    FOREIGN KEY (company_to_invoice_id) REFERENCES core.shipper (shipper_id);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_shipper_id_fkey
    FOREIGN KEY (shipper_id) REFERENCES core.shipper (shipper_id);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_customer_id_fkey
    FOREIGN KEY (customer_id) REFERENCES core.shipper (shipper_id);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_consignee_id_fkey
    FOREIGN KEY (consignee_id) REFERENCES core.consignee (consignee_id);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_departure_airport_fkey
    FOREIGN KEY (departure_airport) REFERENCES core.location (location_id);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_arrival_airport_fkey
    FOREIGN KEY (arrival_airport) REFERENCES core.location (location_id);

ALTER TABLE fact.air_shipments
    ADD CONSTRAINT air_shipments_status_code_id_fkey
    FOREIGN KEY (status_code_id) REFERENCES core.cargo_status (status_code_id);
