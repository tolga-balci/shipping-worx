-- Load airport for decoy shipper 5936 (Bozuyuk), needed by air cargo_id 516 (2026-12-01).
-- Run in the pgAdmin Query Tool as postgres or tolga. Safe to rerun. Does NOT commit.
-- Airport choice: location 391 = Istanbul (IST), chosen for cargo capacity over distance.

BEGIN;

INSERT INTO core.vendor_load_airport (vendor_id, location_id)
VALUES (5936, 391)
ON CONFLICT (vendor_id) DO NOTHING;

-- Check before COMMIT: one row, 5936 / Istanbul.
SELECT v.vendor_id, s.shipper_name, v.location_id, l.location_name AS load_airport
FROM core.vendor_load_airport v
JOIN core.shipper s  ON s.shipper_id = v.vendor_id
JOIN core.location l ON l.location_id = v.location_id
WHERE v.vendor_id = 5936;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
