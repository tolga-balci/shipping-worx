-- Discharge airport for decoy consignee 117 (Bergen), needed by air cargo_id 516 (2026-12-01).
-- Run AFTER script 08 is committed: it creates consignee 117 and the Bergen location.
-- Run in the pgAdmin Query Tool as postgres or tolga. Safe to rerun. Does NOT commit.
-- Airport: Bergen Flesland (BGO). Like the other consignee airports, the row
-- points at the city location.

BEGIN;

INSERT INTO core.customer_discharge_airport (consignee_id, location_id)
VALUES (117, (SELECT location_id FROM core.location WHERE location_locode = 'NOBGO'))
ON CONFLICT (consignee_id) DO NOTHING;

-- Check before COMMIT: one row, 117 / NORDIC FJORD SEAFOODS / Bergen / NOBGO.
SELECT d.consignee_id, c.consignee_name_upper, d.location_id,
       l.location_name AS discharge_airport_city, l.location_locode
FROM core.customer_discharge_airport d
JOIN core.consignee c USING (consignee_id)
JOIN core.location l  USING (location_id)
WHERE d.consignee_id = 117;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
