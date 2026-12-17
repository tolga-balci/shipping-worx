-- Rename decoy shipper 5209 (2026-12-01). Run in the pgAdmin Query Tool as postgres or tolga.
-- Safe to rerun: it changes the row only while it still holds the old name.
-- 4404 (KAHRAMANMARAŞ İPLİK VE DOKUMA SAN.) is not touched.

BEGIN;

UPDATE core.shipper
SET shipper_name = 'KAHRAMANMARAŞ DENİM VE KUMAŞ SAN. A.Ş.'
WHERE shipper_id = 5209
  AND shipper_name = 'KAHRAMANMARAŞ İPLİK VE DOKUMA SAN. A.Ş.';

-- Check before COMMIT: pgAdmin should report 1 row updated, and this result should show
--   4404  KAHRAMANMARAŞ İPLİK VE DOKUMA SAN.
--   5209  KAHRAMANMARAŞ DENİM VE KUMAŞ SAN. A.Ş.
SELECT shipper_id, shipper_name
FROM core.shipper
WHERE shipper_id IN (4404, 5209)
ORDER BY shipper_id;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
