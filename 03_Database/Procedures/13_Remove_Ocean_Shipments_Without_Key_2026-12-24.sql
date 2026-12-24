-- Remove the 20 stored ocean shipments that have no shipment_key (SHWX-00105).
-- Run in the pgAdmin Query Tool (not the PSQL Tool) as postgres or tolga. The script does NOT commit:
-- check the result first.
--
-- WHY: from SHWX-00105 on, both loaders leave out rows with an empty shipment_key (ADR 020, section 7),
-- because a shipment without a key cannot be matched to a stored one. These 20 shipments were loaded
-- before that rule. The next load would find them stored but not in the new files and would stop.
-- Removing them first lets the loads pass. They come back once the source data carries a shipment_key
-- for them and the pipeline is run again.
--
-- THE COST: these 20 shipments leave the fact tables, so reports built on them no longer count them
-- (20 of 2,572 ocean shipments, about 0.8%). Nothing else changes.
--
-- This is a one-off correction of loaded values (an exception to "fix at the source and re-run");
-- running it approves the exception.
--
-- Scope, checked read-only on 2026-12-24: 20 shipments, 19 rows in fact.ocean_fcl_shipments and
-- 2 rows in fact.ocean_lcl_shipments (one shipment has rows in both tables). Every row of these
-- shipments has an empty shipment_key. fact.air_shipments has no row without a key.
-- Table counts before: 2,431 FCL rows, 164 LCL rows, 52 air rows. Expected after: 2,412, 162, 52.

BEGIN;

CREATE TEMP TABLE keyless_shipment (shipment_id bigint PRIMARY KEY) ON COMMIT DROP;

INSERT INTO keyless_shipment (shipment_id) VALUES
    (20251087111347), (20251214910451), (20251216810660), (20251219610912),
    (20251241311351), (20251241511346), (20251241711352), (20251256910774),
    (20251263211341), (20251263311339), (20251264611430), (20251269110876),
    (20251275610936), (20251310011235), (20251310111239), (20251310511240),
    (20251349111661), (20260184101504), (20260184501504), (20260226701873);

-- Guard: the list must hold 20 shipments, the rows found must match the scope above, and no row of a
-- listed shipment may carry a shipment_key. Anything else stops the script before a row is deleted.
DO $$
DECLARE
    n_ids   integer;
    n_fcl   integer;
    n_lcl   integer;
    n_keyed integer;
    reasons text := '';
BEGIN
    SELECT count(*) INTO n_ids FROM keyless_shipment;
    SELECT count(*) INTO n_fcl FROM fact.ocean_fcl_shipments f JOIN keyless_shipment k USING (shipment_id);
    SELECT count(*) INTO n_lcl FROM fact.ocean_lcl_shipments l JOIN keyless_shipment k USING (shipment_id);
    SELECT (SELECT count(*) FROM fact.ocean_fcl_shipments f JOIN keyless_shipment k USING (shipment_id)
             WHERE coalesce(btrim(f.shipment_key), '') <> '')
         + (SELECT count(*) FROM fact.ocean_lcl_shipments l JOIN keyless_shipment k USING (shipment_id)
             WHERE coalesce(btrim(l.shipment_key), '') <> '')
      INTO n_keyed;
    -- Each failed condition is reported in words, with its likely cause. Nothing is deleted.
    IF n_ids <> 20 THEN
        reasons := reasons || format(E'\n  - The script list holds %s shipments, expected 20. The list was edited or damaged.', n_ids);
    END IF;
    IF n_fcl <> 19 THEN
        reasons := reasons || format(E'\n  - %s rows in fact.ocean_fcl_shipments match the list, expected 19. The table changed since the scope check (a load ran, or rows were removed already).', n_fcl);
    END IF;
    IF n_lcl <> 2 THEN
        reasons := reasons || format(E'\n  - %s rows in fact.ocean_lcl_shipments match the list, expected 2. The table changed since the scope check (a load ran, or rows were removed already).', n_lcl);
    END IF;
    IF n_keyed <> 0 THEN
        reasons := reasons || format(E'\n  - %s rows of listed shipments now carry a shipment_key. A newer load wrote them again with a key, so they must stay.', n_keyed);
    END IF;
    IF reasons <> '' THEN
        RAISE EXCEPTION E'Nothing was deleted. The scope check failed:%\nRun ROLLBACK; and ask for a new scope check before trying again.', reasons;
    END IF;
END $$;

DELETE FROM fact.ocean_fcl_shipments f USING keyless_shipment k WHERE f.shipment_id = k.shipment_id;  -- expect DELETE 19
DELETE FROM fact.ocean_lcl_shipments l USING keyless_shipment k WHERE l.shipment_id = k.shipment_id;  -- expect DELETE 2

-- Check before COMMIT. Expected: 2412, 162, 52, 0, 0
SELECT
    (SELECT count(*) FROM fact.ocean_fcl_shipments)                                                   AS fcl_rows,
    (SELECT count(*) FROM fact.ocean_lcl_shipments)                                                   AS lcl_rows,
    (SELECT count(*) FROM fact.air_shipments)                                                         AS air_rows,
    (SELECT count(*) FROM fact.ocean_fcl_shipments f JOIN keyless_shipment k USING (shipment_id))     AS fcl_left,
    (SELECT count(*) FROM fact.ocean_lcl_shipments l JOIN keyless_shipment k USING (shipment_id))     AS lcl_left;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
