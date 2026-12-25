-- 11_reporting_customer_views.sql
-- Views for the Power BI Customers page (SHWX-00123), ADR 023.
--
-- Why: the business rules that join the history archive to the fact tables live in the
-- database, so Power BI, Excel and Python read the same answer. Power BI only presents it.
--
-- Objects, all in the new schema reporting:
--   reporting.customer_volume  one row per volume line: a counted archive container, or a
--                              fact table row
--   reporting.customer         consignee_id and name (the customer of these views)
--   reporting.account_manager  account_manager_id and name
--
-- Rules:
--   * Customer means consignee (consignee_id).
--   * history.shipments_archive is used up to 2025-12-31, the fact tables from
--     2026-01-01 (cutover_date below). The two are never added for the same period.
--   * Archive TEU: each shipment_key and container_id is counted once, 20FT = 1,
--     40FT = 2. The archive repeats a container on many rows.
--   * Air rows carry 0 TEU. They count towards shipment keys only.
--   * The archive has no account manager: account_manager_id is NULL on its rows.
--   * A row with no sail or departure date is left out.
--   * as_of_date is the newest source_manifest_timestamp across the three fact tables.
--
-- Run in the pgAdmin Query Tool (not the PSQL Tool) as postgres. There is no COMMIT in
-- this file. Read the result of the last SELECT (one row), then run COMMIT; or ROLLBACK;
--
-- Safe to re-run: CREATE SCHEMA IF NOT EXISTS and CREATE OR REPLACE VIEW. The views store
-- no data.

BEGIN;

CREATE SCHEMA IF NOT EXISTS reporting;

COMMENT ON SCHEMA reporting IS
    'Read-only views for reporting tools. Business rules that combine sources live here (ADR 023).';

CREATE OR REPLACE VIEW reporting.customer_volume AS
WITH setting AS (
    SELECT DATE '2026-01-01' AS cutover_date
),
as_of AS (
    SELECT max(newest)::date AS as_of_date
    FROM (
        SELECT max(source_manifest_timestamp) AS newest FROM fact.ocean_fcl_shipments
        UNION ALL
        SELECT max(source_manifest_timestamp) FROM fact.ocean_lcl_shipments
        UNION ALL
        SELECT max(source_manifest_timestamp) FROM fact.air_shipments
    ) per_table
),
archive AS (
    SELECT DISTINCT
        a.consignee_id,
        a.shipment_key,
        a.container_id,
        a.feeder_sail_date::date AS sail_date,
        (CASE WHEN a."40_ft_container"::numeric > 0 THEN 2
              WHEN a."20_ft_container"::numeric > 0 THEN 1
              ELSE 0 END)::numeric AS teu
    FROM history.shipments_archive a CROSS JOIN setting s
    WHERE a.feeder_sail_date < s.cutover_date
),
ocean AS (
    SELECT consignee_id, shipment_key, feeder_sail_date, container_count, container_size,
           account_manager_id, 'Ocean FCL'::text AS source
    FROM fact.ocean_fcl_shipments
    UNION ALL
    SELECT consignee_id, shipment_key, feeder_sail_date, container_count, container_size,
           account_manager_id, 'Ocean LCL'::text
    FROM fact.ocean_lcl_shipments
),
lines AS (
    SELECT consignee_id::integer AS consignee_id,
           shipment_key::text    AS shipment_key,
           sail_date,
           teu,
           NULL::integer         AS account_manager_id,
           'Archive'::text       AS source
    FROM archive
    UNION ALL
    SELECT o.consignee_id::integer,
           o.shipment_key::text,
           o.feeder_sail_date::date,
           (o.container_count * CASE o.container_size WHEN '40FT' THEN 2
                                                      WHEN '20FT' THEN 1
                                                      ELSE 0 END)::numeric,
           o.account_manager_id::integer,
           o.source
    FROM ocean o CROSS JOIN setting s
    WHERE o.feeder_sail_date >= s.cutover_date
    UNION ALL
    SELECT f.consignee_id::integer,
           f.shipment_key::text,
           f.departure_date::date,
           0::numeric,
           f.account_manager_id::integer,
           'Air'::text
    FROM fact.air_shipments f CROSS JOIN setting s
    WHERE f.departure_date >= s.cutover_date
)
SELECT l.consignee_id, l.shipment_key, l.sail_date, l.teu, l.account_manager_id,
       l.source, a.as_of_date
FROM lines l CROSS JOIN as_of a;

COMMENT ON VIEW reporting.customer_volume IS
    'Volume lines by customer (consignee): history archive up to 2025-12-31, fact tables from 2026-01-01. ADR 023.';

CREATE OR REPLACE VIEW reporting.customer AS
SELECT consignee_id, consignee_name_proper AS customer
FROM core.consignee;

CREATE OR REPLACE VIEW reporting.account_manager AS
SELECT account_manager_id,
       concat_ws(' ', account_manager_first_name, account_manager_last_name) AS account_manager
FROM core.account_manager_view;

-- Read access for the reporting role.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mcp_reader') THEN
        GRANT USAGE ON SCHEMA reporting TO mcp_reader;
        GRANT SELECT ON reporting.customer_volume, reporting.customer,
                        reporting.account_manager TO mcp_reader;
    END IF;
END $$;

-- Pre-commit check: one row. The expected values hold for data as of 2026-12-17.
-- Match: run COMMIT;  otherwise: run ROLLBACK;
SELECT
    count(*)                                                  AS lines,          -- expect 7312
    round(sum(teu) FILTER (WHERE sail_date >  (as_of_date - INTERVAL '12 months')::date
                             AND sail_date <= as_of_date))    AS teu_last_12m,   -- expect 7339
    round(sum(teu) FILTER (WHERE sail_date <= (as_of_date - INTERVAL '12 months')::date))
                                                              AS teu_prior,      -- expect 8679
    max(as_of_date)                                           AS as_of_date,     -- expect 2026-12-17
    count(*) FILTER (WHERE consignee_id IS NULL)              AS no_customer,    -- expect 0
    count(*) FILTER (WHERE source = 'Archive' AND sail_date >= DATE '2026-01-01')
                                                              AS archive_after_cutover, -- expect 0
    count(*) FILTER (WHERE source <> 'Archive' AND sail_date < DATE '2026-01-01')
                                                              AS facts_before_cutover,  -- expect 0
    has_table_privilege('mcp_reader', 'reporting.customer_volume', 'SELECT')
                                                              AS reader_can_select      -- expect true
FROM reporting.customer_volume;
