-- Retire duplicate decoy shipper 9407; the correct shipper_id is 6832 (2026-12-01).
-- Run in the pgAdmin Query Tool as postgres. The script does NOT commit: check the result first.
--
-- NOTE: 9 rows in fact.ocean_fcl_shipments name 9407 as company_to_invoice_id, so they
-- must be repointed before the delete. This is a one-off correction of loaded values
-- (an exception to "fix at the source and re-run"); running it approves the exception.
-- The source mapping in ConversionTable-ERPVendorName.csv now resolves to 6832.

BEGIN;

UPDATE fact.ocean_fcl_shipments          -- expect UPDATE 9
SET company_to_invoice_id = 6832
WHERE company_to_invoice_id = 9407;

DELETE FROM core.shipper_load_port             WHERE shipper_id = 9407;   -- expect DELETE 1
DELETE FROM core.shipper_inland_transport_mode WHERE shipper_id = 9407;   -- expect DELETE 1
DELETE FROM core.shipper_payment_terms         WHERE shipper_id = 9407;   -- expect DELETE 1
DELETE FROM core.shipper_location              WHERE shipper_id = 9407;   -- expect DELETE 0
-- A remaining reference anywhere else makes the next statement fail, which is intended.
DELETE FROM core.shipper                       WHERE shipper_id = 9407;   -- expect DELETE 1

-- Check before COMMIT. Expected: 0, 9, 195, 1868, 195
SELECT
    (SELECT count(*) FROM core.shipper WHERE shipper_id = 9407)                          AS shipper_9407,
    (SELECT count(*) FROM fact.ocean_fcl_shipments WHERE company_to_invoice_id = 6832)   AS fcl_invoiced_6832,
    (SELECT count(*) FROM core.shipper)                                                  AS shippers,
    (SELECT count(*) FROM fact.ocean_fcl_shipments)                                      AS fcl_rows,
    (SELECT count(*) FROM core.shipper_load_port)                                        AS load_port_rows;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
