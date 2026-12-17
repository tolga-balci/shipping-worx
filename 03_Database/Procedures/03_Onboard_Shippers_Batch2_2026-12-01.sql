-- Onboard 20 decoy shippers, batch 2 (2026-12-01). Run in the pgAdmin Query Tool as postgres or tolga.
-- Safe to rerun. The script does NOT commit: check the result first.
-- Not included: 5936 and 8014, already inserted by batch 1.

BEGIN;

INSERT INTO core.shipper (shipper_id, shipper_name)
VALUES
    (5209, 'KAHRAMANMARAŞ DENİM VE KUMAŞ SAN. A.Ş.'),   -- name corrected, see script 04
    (6711, 'DENİZLİ HAVLU VE EV TEKSTİLİ SAN. LTD. ŞTİ.'),
    (6497, 'UŞAK BATTANİYE VE YÜN SAN. A.Ş.'),
    (2706, 'KÜTAHYA PORSELEN VE ÇİNİ SAN. A.Ş.'),
    (8742, 'KONYA TARIM MAKİNELERİ SAN. VE TİC. A.Ş.'),
    (1980, 'MALATYA KAYISI VE KURUYEMİŞ SAN. LTD. ŞTİ.'),
    (9725, 'HADIMKÖY OTOMOTİV PARÇA SAN. A.Ş.'),
    (8573, 'TİRE SÜT VE SÜT ÜRÜNLERİ SAN. A.Ş.'),
    (5509, 'KEMALPAŞA AMBALAJ VE KAĞIT SAN. A.Ş.'),
    (9667, 'HEREKE İPEK HALI SAN. LTD. ŞTİ.'),
    (3626, 'KÖSEKÖY LASTİK VE KAUÇUK SAN. A.Ş.'),
    (3741, 'CEYHAN PETROKİMYA SAN. VE TİC. A.Ş.'),
    (5637, 'ZONGULDAK KÖMÜR VE MADENCİLİK SAN. A.Ş.'),
    (1526, 'ISPARTA GÜL YAĞI VE KOZMETİK SAN. LTD. ŞTİ.'),
    (1828, 'AFYON MERMER VE DOĞALTAŞ SAN. A.Ş.'),
    (6739, 'GAZİANTEP HALI VE POLİPROPİLEN SAN. A.Ş.'),
    (9508, 'SAKARYA OTOMOTİV VE YEDEK PARÇA SAN. A.Ş.'),
    (7384, 'BOLU BEYAZ ET VE GIDA SAN. A.Ş.'),
    (4121, 'ÇORUM TUĞLA VE KİREMİT SAN. A.Ş.'),
    (6789, 'AKHİSAR ZEYTİN VE ZEYTİNYAĞI SAN. LTD. ŞTİ.')
ON CONFLICT (shipper_id) DO NOTHING;

-- The shipper's own location.
INSERT INTO core.shipper_location (shipper_id, location_id)
VALUES
    (5209, 446),   -- Kahramanmaraş
    (6711, 372),   -- Denizli
    (6497, 440),   -- Uşak
    (2706, 407),   -- Kütahya
    (8742, 404),   -- Konya
    (1980, 410),   -- Malatya
    (9725, 444),   -- Hadımköy
    (8573, 453),   -- Tire
    (5509, 466),   -- Kemalpaşa
    (9667, 463),   -- Hereke
    (3626, 459),   -- Köseköy
    (3741, 449),   -- Ceyhan
    (5637, 442),   -- Zonguldak
    (1526, 389),   -- Isparta
    (1828, 469),   -- Afyonkarahisar
    (6739, 473),   -- Gaziantep
    (9508, 428),   -- Sakarya
    (7384, 358),   -- Bolu
    (4121, 461),   -- Çorum
    (6789, 349)    -- Akhisar
ON CONFLICT (shipper_id, location_id) DO NOTHING;

INSERT INTO core.shipper_load_port (shipper_id, location_id)
VALUES
    (5209, 20),    -- İskenderun
    (6711,  7),    -- Alsancak
    (6497,  7),    -- Alsancak
    (2706, 13),    -- Gemlik
    (8742,  1),    -- Mersin
    (1980,  1),    -- Mersin
    (9725,  8),    -- Ambarlı
    (8573,  7),    -- Alsancak
    (5509,  7),    -- Alsancak
    (9667, 17),    -- Yılport
    (3626, 11),    -- Evyap
    (3741,  1),    -- Mersin
    (5637, 17),    -- Yılport
    (1526,  4),    -- Antalya
    (1828,  7),    -- Alsancak
    (6739, 20),    -- İskenderun
    (9508, 24),    -- Yarımca
    (7384, 11),    -- Evyap
    (4121, 23),    -- Samsun
    (6789,  2)     -- Aliağa
ON CONFLICT (shipper_id, location_id) DO NOTHING;

-- core.terminal_function_code: 1 = Port, 2 = Rail terminal, 3 = Road terminal.
INSERT INTO core.shipper_inland_transport_mode (shipper_id, function_id)
VALUES
    (5209, '3'), (6711, '2'), (6497, '3'), (2706, '2'), (8742, '2'),
    (1980, '2'), (9725, '3'), (8573, '3'), (5509, '3'), (9667, '1'),
    (3626, '3'), (3741, '1'), (5637, '2'), (1526, '3'), (1828, '2'),
    (6739, '2'), (9508, '3'), (7384, '3'), (4121, '3'), (6789, '3')
ON CONFLICT (shipper_id, function_id) DO NOTHING;

INSERT INTO core.shipper_payment_terms (shipper_id, shipper_payment_terms_days)
VALUES
    (5209, 45), (6711, 60), (6497, 30), (2706, 45), (8742, 60),
    (1980, 30), (9725, 45), (8573, 60), (5509, 30), (9667, 45),
    (3626, 60), (3741, 30), (5637, 45), (1526, 60), (1828, 30),
    (6739, 45), (9508, 60), (7384, 30), (4121, 45), (6789, 60)
ON CONFLICT (shipper_id) DO NOTHING;

-- Check before COMMIT: exactly 20 rows, matching your list.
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
WHERE s.shipper_id IN (5209, 6711, 6497, 2706, 8742, 1980, 9725, 8573, 5509, 9667,
                       3626, 3741, 5637, 1526, 1828, 6739, 9508, 7384, 4121, 6789)
ORDER BY s.shipper_id;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
