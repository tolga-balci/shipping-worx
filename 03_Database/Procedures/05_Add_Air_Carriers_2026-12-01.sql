-- Add two airlines to core.carrier (2026-12-01). Run in the pgAdmin Query Tool as postgres or tolga.
-- Safe to rerun. The script does NOT commit: check the result first.
--
-- Airlines in this table follow the air convention, not SCAC:
--   carrier_code = 3-digit IATA air waybill prefix, is_scac = false,
--   iata_code    = 2-letter IATA airline designator.
-- carrier_code is text: keep the leading zeros of '006'.

BEGIN;

INSERT INTO core.carrier
    (carrier_code, carrier_name,      is_scac, iata_code, status,   status_note, source,     is_canonical)
VALUES
    ('125',        'BRITISH AIRWAYS', false,   'BA',      'active', NULL,        'verified', true),
    ('006',        'DELTA AIR LINES', false,   'DL',      'active', NULL,        'verified', true)
ON CONFLICT (carrier_code) DO NOTHING;

-- Check before COMMIT: exactly these 2 rows.
SELECT carrier_code, carrier_name, is_scac, iata_code, status, status_note, source, is_canonical
FROM core.carrier
WHERE carrier_code IN ('125', '006')
ORDER BY carrier_code;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
