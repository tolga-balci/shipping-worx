-- Onboard 10 decoy shippers (2026-12-01). Run in the pgAdmin Query Tool as postgres or tolga.
-- Safe to rerun. The script does NOT commit: check both results first.
-- 2841 and 8014 use the existing province-city locations (Kayseri 471, Eskisehir 472),
-- because their districts are not in core.location (decided 2026-12-01).

BEGIN;

INSERT INTO core.shipper (shipper_id, shipper_name)
VALUES
    (4127, 'GEBZE OTOMOTİV YAN SANAYİ A.Ş.'),
    (8253, 'TORBALI TARIM ÜRÜNLERİ SAN. VE TİC. A.Ş.'),
    (3169, 'KESTEL DERİ VE KONFEKSİYON SAN. LTD. ŞTİ.'),
    (9284, 'OSTİM MAKİNE İMALAT SAN. A.Ş.'),
    (1758, 'KARABÜK DEMİR ÇELİK SAN. A.Ş.'),
    (6395, 'AKSARAY UN VE UNLU MAMULLER SAN. A.Ş.'),
    (7462, 'ŞAHİNBEY BAHARAT VE GIDA SAN. A.Ş.'),
    (5936, 'BOZÜYÜK SERAMİK VE CAM SAN. A.Ş.'),
    (2841, 'YAHYALI HALI VE TEKSTİL SAN. LTD. ŞTİ.'),
    (8014, 'ODUNPAZARI MOBİLYA VE AHŞAP SAN. LTD. ŞTİ.')
ON CONFLICT (shipper_id) DO NOTHING;

-- The shipper's own location.
INSERT INTO core.shipper_location (shipper_id, location_id)
VALUES
    (4127, 445),   -- Gebze
    (8253, 455),   -- Torbalı
    (3169, 460),   -- Kestel
    (9284, 457),   -- OSTİM
    (1758, 465),   -- Karabük
    (6395, 443),   -- Aksaray
    (7462, 467),   -- Şahinbey
    (5936, 451),   -- Bozüyük
    (2841, 471),   -- Kayseri
    (8014, 472)    -- Eskişehir
ON CONFLICT (shipper_id, location_id) DO NOTHING;

INSERT INTO core.shipper_load_port (shipper_id, location_id)
VALUES
    (4127, 17),    -- Yılport
    (8253,  7),    -- Alsancak
    (3169, 13),    -- Gemlik
    (9284,  1),    -- Mersin
    (1758, 10),    -- Asyaport (location 10 is named Tekirdağ)
    (6395,  1),    -- Mersin
    (7462, 20),    -- İskenderun
    (5936,  2),    -- Aliağa
    (2841,  1),    -- Mersin
    (8014,  2)     -- Aliağa
ON CONFLICT (shipper_id, location_id) DO NOTHING;

-- core.terminal_function_code: 1 = Port, 2 = Rail terminal, 3 = Road terminal.
INSERT INTO core.shipper_inland_transport_mode (shipper_id, function_id)
VALUES
    (4127, '1'),
    (8253, '3'),
    (3169, '3'),
    (9284, '2'),
    (1758, '2'),
    (6395, '3'),
    (7462, '1'),
    (5936, '2'),
    (2841, '3'),
    (8014, '3')
ON CONFLICT (shipper_id, function_id) DO NOTHING;

INSERT INTO core.shipper_payment_terms (shipper_id, shipper_payment_terms_days)
VALUES
    (4127, 30),
    (8253, 45),
    (3169, 60),
    (9284, 30),
    (1758, 45),
    (6395, 60),
    (7462, 45),
    (5936, 60),
    (2841, 30),
    (8014, 30)
ON CONFLICT (shipper_id) DO NOTHING;

-- Check before COMMIT: exactly 10 rows, matching your list. A wrong name, or a
-- shipper appearing twice, means something already existed: run ROLLBACK.
SELECT s.shipper_id, s.shipper_name, loc.location_name AS location,
       tm.function_id AS mode, port.location_name AS load_port,
       pt.shipper_payment_terms_days AS payment_days
FROM core.shipper s
JOIN core.shipper_location sl              USING (shipper_id)
JOIN core.location loc                     ON loc.location_id = sl.location_id
JOIN core.shipper_load_port slp            USING (shipper_id)
JOIN core.location port                    ON port.location_id = slp.location_id
JOIN core.shipper_inland_transport_mode tm USING (shipper_id)
JOIN core.shipper_payment_terms pt         USING (shipper_id)
WHERE s.shipper_id IN (4127, 8253, 3169, 9284, 1758, 6395, 7462, 5936, 2841, 8014)
ORDER BY s.shipper_id;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
