-- 09_drop_scratch_schema.sql
-- SHWX-00096: drop the unused scratch schema.
--
-- Why: scratch.shipment_load_test was only used by the old shipment load safety
-- test. That test now runs on a throwaway PostgreSQL cluster (SHWX-00065), so the
-- schema has no user. The table holds 0 rows and nothing depends on it.
--
-- Run in the pgAdmin Query Tool (not the PSQL Tool) as postgres.
-- There is no COMMIT in this file. Read the result of the last SELECT,
-- then run COMMIT; or ROLLBACK;
--
-- Safe to re-run: every step tolerates a schema that is already gone.

BEGIN;

-- Guard 1: stop if the table holds any row.
DO $$
DECLARE
    n bigint;
BEGIN
    IF to_regclass('scratch.shipment_load_test') IS NOT NULL THEN
        EXECUTE 'SELECT count(*) FROM scratch.shipment_load_test' INTO n;
        IF n > 0 THEN
            RAISE EXCEPTION 'scratch.shipment_load_test holds % rows. Nothing dropped.', n;
        END IF;
    END IF;
END $$;

-- Guard 2: stop if the schema holds anything besides the table and its primary key index.
DO $$
DECLARE
    extra text;
BEGIN
    IF to_regnamespace('scratch') IS NOT NULL THEN
        SELECT string_agg(c.relname || ' (' || c.relkind::text || ')', ', ')
          INTO extra
          FROM pg_class c
         WHERE c.relnamespace = 'scratch'::regnamespace
           AND c.relname NOT IN ('shipment_load_test', 'shipment_load_test_pkey');
        IF extra IS NOT NULL THEN
            RAISE EXCEPTION 'scratch holds other objects: %. Nothing dropped.', extra;
        END IF;
        IF EXISTS (SELECT 1 FROM pg_proc WHERE pronamespace = 'scratch'::regnamespace) THEN
            RAISE EXCEPTION 'scratch holds functions. Nothing dropped.';
        END IF;
    END IF;
END $$;

-- No CASCADE: if anything still depends on these objects, the statement fails.
DROP TABLE IF EXISTS scratch.shipment_load_test;
DROP SCHEMA IF EXISTS scratch;

-- Check: expect one row, both columns true.
SELECT to_regnamespace('scratch') IS NULL            AS schema_gone,
       to_regclass('scratch.shipment_load_test') IS NULL AS table_gone;

-- Match (true, true): run COMMIT;  otherwise: run ROLLBACK;
