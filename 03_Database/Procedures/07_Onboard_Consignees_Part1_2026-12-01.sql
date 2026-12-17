-- Onboard 4 decoy consignees, part 1 (2026-12-01). Run in the pgAdmin Query Tool as postgres or tolga.
-- Safe to rerun. The script does NOT commit: check the result first.
-- Only the consignees whose location and discharge port already exist in core.location.
-- The other 16 supplied rows wait for their locations.

BEGIN;

INSERT INTO core.consignee (consignee_id, consignee_name_upper, consignee_name_proper)
VALUES
    (163, 'LION CITY ELECTRONICS',     'Lion City Electronics'),
    (276, 'CARIBE COFFEE EXPORTERS',   'Caribe Coffee Exporters'),
    (336, 'GULF STAR PETROCHEM',       'Gulf Star Petrochem'),
    (712, 'PEACHTREE DISTRIBUTION',    'Peachtree Distribution')
ON CONFLICT (consignee_id) DO NOTHING;

-- The consignee's own location (final destination).
INSERT INTO core.consignee_location (consignee_id, location_id)
VALUES
    (163, 495),    -- Singapore
    (276, 488),    -- Cartagena
    (336,   6),    -- Houston
    (712, 350)     -- Atlanta
ON CONFLICT (consignee_id, location_id) DO NOTHING;

INSERT INTO core.consignee_discharge_port (consignee_id, location_id)
VALUES
    (163, 495),    -- Singapore  (SGSIN)
    (276, 488),    -- Cartagena  (COCTG)
    (336,   6),    -- Houston    (USHOU)
    (712,   5)     -- Savannah   (USSAV)
ON CONFLICT (consignee_id, location_id) DO NOTHING;

-- core.incoterms: 2 = FCA, 3 = FAS, 4 = FOB, 6 = CIF.
INSERT INTO core.consignee_freight_terms (consignee_id, term_id)
VALUES
    (163, 6),
    (276, 4),
    (336, 3),
    (712, 2)
ON CONFLICT (consignee_id, term_id) DO NOTHING;

-- core.terminal_function_code: 1 = Port, 3 = Road terminal.
INSERT INTO core.consignee_inland_transport_mode (consignee_id, function_id)
VALUES
    (163, '1'),
    (276, '1'),
    (336, '1'),
    (712, '3')
ON CONFLICT (consignee_id, function_id) DO NOTHING;

INSERT INTO core.consignee_payment_terms (consignee_id, payment_term_days)
VALUES
    (163, 45),
    (276,  0),
    (336, 45),
    (712, 15)
ON CONFLICT (consignee_id) DO NOTHING;

-- Check before COMMIT: exactly 4 rows, matching your list.
SELECT c.consignee_id, c.consignee_name_upper, c.consignee_name_proper,
       loc.location_name AS location, port.location_locode AS port_code,
       tm.function_id AS mode, ft.term_id, pt.payment_term_days
FROM core.consignee c
JOIN core.consignee_location cl              USING (consignee_id)
JOIN core.location loc                       ON loc.location_id = cl.location_id
JOIN core.consignee_discharge_port dp        USING (consignee_id)
JOIN core.location port                      ON port.location_id = dp.location_id
JOIN core.consignee_inland_transport_mode tm USING (consignee_id)
JOIN core.consignee_freight_terms ft         USING (consignee_id)
JOIN core.consignee_payment_terms pt         USING (consignee_id)
WHERE c.consignee_id IN (163, 276, 336, 712)
ORDER BY c.consignee_id;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
