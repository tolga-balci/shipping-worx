-- Inland transport mode for the 32 shippers that had none (2026-12-01).
-- Run in the pgAdmin Query Tool as postgres or tolga. The script does NOT commit.
-- function_id: '1' Port, '2' Rail terminal, '3' Road terminal.

BEGIN;

INSERT INTO core.shipper_inland_transport_mode (shipper_id, function_id)
VALUES
    (1303, '3'),   -- Aksaray
    (1598, '3'),   -- Hadımköy
    (1756, '2'),   -- Gebze
    (1818, '3'),   -- Kahramanmaraş
    (2005, '3'),   -- Kırşehir
    (2166, '3'),   -- Babadağ
    (2417, '1'),   -- Ceyhan
    (2713, '2'),   -- Van
    (3088, '2'),   -- Bozüyük
    (3163, '3'),   -- Kırklareli
    (3231, '3'),   -- Eskişehir
    (3607, '3'),   -- Tire
    (3690, '1'),   -- Samsun
    (3947, '3'),   -- Gaziantep
    (4203, '3'),   -- Merkezefendi
    (4240, '1'),   -- Ambarlı
    (4861, '2'),   -- Torbalı
    (5154, '3'),   -- Adıyaman
    (5978, '2'),   -- OSTİM
    (6276, '3'),   -- Kilis
    (6449, '2'),   -- Köseköy
    (6610, '3'),   -- Kestel
    (7421, '3'),   -- Çorum
    (8329, '3'),   -- Bozova
    (8437, '2'),   -- Hereke
    (8657, '3'),   -- Mardin
    (8910, '3'),   -- Afyonkarahisar
    (9097, '2'),   -- Kemalpaşa
    (9270, '3'),   -- Şahinbey
    (9335, '2'),   -- Elazığ
    (9336, '2'),   -- Kayseri
    (9372, '3')    -- Kayseri
ON CONFLICT (shipper_id, function_id) DO NOTHING;     -- expect INSERT 0 32

-- Check before COMMIT. Expected: 195, 20, 43, 132, 0, 0
SELECT
    (SELECT count(*) FROM core.shipper_inland_transport_mode)                          AS mode_rows,
    (SELECT count(*) FROM core.shipper_inland_transport_mode WHERE function_id = '1')  AS port,
    (SELECT count(*) FROM core.shipper_inland_transport_mode WHERE function_id = '2')  AS rail,
    (SELECT count(*) FROM core.shipper_inland_transport_mode WHERE function_id = '3')  AS road,
    (SELECT count(*) FROM core.shipper s
      WHERE NOT EXISTS (SELECT 1 FROM core.shipper_inland_transport_mode m
                         WHERE m.shipper_id = s.shipper_id))                           AS shippers_without_mode,
    (SELECT count(*) FROM (SELECT shipper_id FROM core.shipper_inland_transport_mode
                            GROUP BY shipper_id HAVING count(*) > 1) d)                AS shippers_with_two_modes;

-- Results match: run   COMMIT;
-- Otherwise:     run   ROLLBACK;
