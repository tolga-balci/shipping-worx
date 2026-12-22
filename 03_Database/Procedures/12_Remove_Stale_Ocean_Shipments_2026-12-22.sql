-- Remove 44 stale ocean shipments left behind by the 2026-12-22 reload (SHWX-00104).
-- Run in the pgAdmin Query Tool (not the PSQL Tool) as postgres or tolga. The script does NOT commit:
-- check the result first.
--
-- WHY: a load replaces only the shipments named in its files (ADR 020), so a shipment that
-- left the ERP export, or was dropped by Phase 0, stays in the tables.
-- After the December reload, 47 September rows were such leftovers. This script removes 44.
--   24 shipments: valid 2025 shipments. A 2026 shipment reuses their cargo number and Phase 0
--                 kept only the 2026 one (cargo numbers restart every year). They were removed by
--                 mistake; they return once Phase 0 is fixed (SHWX-00109, ADR 022) and the loads are rerun.
--   18 shipments: Phase 0 now drops them (no workable container size data)
--    2 shipments: the newest ERP record has a cancelled route
-- NOT removed (known exceptions of ADR 019; Tolga decided in 2026-09 to leave them alone, decision O11): cargo 7526, 7527 and 7528 (shipment_id
-- 20260752606967, 20260752707173, 20260752806974).
--
-- This is a one-off correction of loaded values (an exception to "fix at the source and
-- re-run"); running it approves the exception. Lasting fixes: SHWX-00105 (loader report) and SHWX-00109 (Phase 0).
--
-- Scope, checked read-only on 2026-12-22 (all 44 shipments sit in exactly one table):
--   27 rows in fact.ocean_fcl_shipments, 17 rows in fact.ocean_lcl_shipments.

BEGIN;

CREATE TEMP TABLE stale_shipment (shipment_id bigint PRIMARY KEY) ON COMMIT DROP;

INSERT INTO stale_shipment (shipment_id) VALUES
    -- 24 valid 2025 shipments whose cargo number a 2026 shipment reuses (2025 bookings: 20251...)
    (20251166511729), (20251167710682), (20251171010612), (20251171910472),
    (20251172610589), (20251173310593), (20251173410571), (20251193811829),
    (20251215011778), (20251238310586), (20251256910774), (20251264411337),
    (20251267810869), (20251316711315), (20251322411377), (20251324211424),
    (20251324311422), (20251324411421), (20251328511455), (20251347511621),
    (20251349011660), (20251357511809), (20251357611802), (20251359411830),
    -- 20 cargos no longer in the export (2026 bookings: 2026...), without 7526/7527/7528
    (20260073000703), (20260088900659), (20260093800707), (20260150301185),
    (20260174201388), (20260227101878), (20260240101956), (20260247202007),
    (20260391703332), (20260461803873), (20260468703929), (20260642405445),
    (20260754906433), (20260905607726), (20260983307741), (20260984108437),
    (20261004708532), (20261078409169), (20261159809880), (20261159909881);

-- Guard: the list must hold 44 shipments, none of them a known-exception shipment (decision O11), and the rows found
-- must match the scope above. Anything else stops the script before a row is deleted.
DO $$
DECLARE
    n_ids  integer;
    n_fcl  integer;
    n_lcl  integer;
    n_both integer;
    n_o11  integer;
    reasons text := '';
BEGIN
    SELECT count(*) INTO n_ids FROM stale_shipment;
    SELECT count(*) INTO n_fcl FROM fact.ocean_fcl_shipments f JOIN stale_shipment s USING (shipment_id);
    SELECT count(*) INTO n_lcl FROM fact.ocean_lcl_shipments l JOIN stale_shipment s USING (shipment_id);
    SELECT count(*) INTO n_both
      FROM (SELECT shipment_id FROM fact.ocean_fcl_shipments
            INTERSECT SELECT shipment_id FROM fact.ocean_lcl_shipments) b
      JOIN stale_shipment s USING (shipment_id);
    SELECT count(*) INTO n_o11 FROM stale_shipment
     WHERE shipment_id IN (20260752606967, 20260752707173, 20260752806974);
    -- Each failed condition is reported in words, with its likely cause. Nothing is deleted.
    IF n_ids <> 44 THEN
        reasons := reasons || format(E'\n  - The script list holds %s shipments, expected 44. The list was edited or damaged.', n_ids);
    END IF;
    IF n_fcl <> 27 THEN
        reasons := reasons || format(E'\n  - %s rows in fact.ocean_fcl_shipments match the list, expected 27. The table changed since the scope check (a load ran, or rows were removed already).', n_fcl);
    END IF;
    IF n_lcl <> 17 THEN
        reasons := reasons || format(E'\n  - %s rows in fact.ocean_lcl_shipments match the list, expected 17. The table changed since the scope check (a load ran, or rows were removed already).', n_lcl);
    END IF;
    IF n_both <> 0 THEN
        reasons := reasons || format(E'\n  - %s listed shipments now sit in both ocean tables. A newer load wrote them again, so they are no longer stale.', n_both);
    END IF;
    IF n_o11 <> 0 THEN
        reasons := reasons || format(E'\n  - %s listed shipments belong to the known exceptions, decision O11 (cargo 7526, 7527, 7528), which must stay.', n_o11);
    END IF;
    IF reasons <> '' THEN
        RAISE EXCEPTION E'Nothing was deleted. The scope check failed:%\nRun ROLLBACK; and ask for a new scope check before trying again.', reasons;
    END IF;
END $$;

DELETE FROM fact.ocean_fcl_shipments f USING stale_shipment s WHERE f.shipment_id = s.shipment_id;  -- expect DELETE 27
DELETE FROM fact.ocean_lcl_shipments l USING stale_shipment s WHERE l.shipment_id = s.shipment_id;  -- expect DELETE 17

-- Check before COMMIT. Expected: 2386, 164, 52, 0, 3, 0
SELECT
    (SELECT count(*) FROM fact.ocean_fcl_shipments)                                              AS fcl_rows,
    (SELECT count(*) FROM fact.ocean_lcl_shipments)                                              AS lcl_rows,
    (SELECT count(*) FROM fact.air_shipments)                                                    AS air_rows,
    (SELECT count(*) FROM fact.ocean_fcl_shipments f JOIN stale_shipment s USING (shipment_id))  AS fcl_stale_left,
    (SELECT count(*) FROM fact.ocean_lcl_shipments
      WHERE shipment_id IN (20260752606967, 20260752707173, 20260752806974))                     AS o11_kept,
    (SELECT count(*) FROM fact.ocean_lcl_shipments l JOIN stale_shipment s USING (shipment_id))  AS lcl_stale_left;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
