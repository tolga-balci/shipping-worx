-- 10_core_calendar_date.sql
-- Date table for the Power BI reporting layer (SHWX-00068).
--
-- Why: the fact tables carry dates (feeder_sail_date, departure_date, booking_date and
-- others) but no date dimension exists. One table in the database gives every report the
-- same definition of year, quarter, month, week and financial year.
--
-- Range: 2025-01-01 to 2035-12-31 (4,017 days). The table has its own fixed range and
-- does not depend on the dates in the facts.
--
-- Rules:
--   * Weeks start on Monday. week_start_date is the Monday of the week; iso_week and
--     iso_year follow ISO 8601 (the ISO year differs from the calendar year around
--     1 January). day_of_week runs from 1 (Monday) to 7 (Sunday).
--   * Financial year: set by fy_start_month below. 1 (January) today, so the financial
--     year equals the calendar year. For a later start month the financial year is named
--     after the calendar year in which it ends. Change the one number, run the script
--     again: the upsert corrects every row.
--   * year_month (2026-01) and iso_week_label (2026-W01) are text labels with a leading
--     zero, so they sort correctly and cannot be misread. The numeric columns stay numbers.
--   * Names are stored in English and Turkish, so reports do not depend on the locale
--     of the machine that opens them.
--   * Holidays are not part of this table. They go in a separate table (regional
--     holidays), to be designed once the source of the holiday dates is decided.
--
-- Run in the pgAdmin Query Tool (not the PSQL Tool) as postgres, so the default
-- privileges give mcp_reader read access. There is no COMMIT in this file. Read the
-- result of the last SELECT (one row), then run COMMIT; or ROLLBACK;
--
-- Safe to re-run: the table is created only if missing and the rows are upserted. This
-- is derived data, so a re-run replaces the values with the current rule (DO UPDATE,
-- not DO NOTHING).

BEGIN;

CREATE TABLE IF NOT EXISTS core.calendar_date (
    calendar_date      date      PRIMARY KEY,
    date_id            integer   NOT NULL UNIQUE,   -- yyyymmdd, for example 20261224
    year               smallint  NOT NULL,
    quarter            smallint  NOT NULL,
    month              smallint  NOT NULL,
    month_name_en      text      NOT NULL,
    month_name_tr      text      NOT NULL,
    day_of_month       smallint  NOT NULL,
    day_of_year        smallint  NOT NULL,
    day_of_week        smallint  NOT NULL,          -- 1 = Monday ... 7 = Sunday
    day_name_en        text      NOT NULL,
    day_name_tr        text      NOT NULL,
    is_weekend         boolean   NOT NULL,
    week_start_date    date      NOT NULL,          -- the Monday of the week
    iso_week           smallint  NOT NULL,
    iso_year           smallint  NOT NULL,
    financial_year     smallint  NOT NULL,
    financial_quarter  smallint  NOT NULL,
    financial_month    smallint  NOT NULL,         -- 1 = first month of the financial year
    year_month         text      NOT NULL,         -- label with leading zero, for example 2026-01
    iso_week_label     text      NOT NULL          -- label with leading zero, for example 2026-W01
);

COMMENT ON TABLE core.calendar_date IS
    'Date table 2025-01-01 to 2035-12-31. Monday weeks, ISO week numbers, financial year fields. Built by Schema/10_core_calendar_date.sql (SHWX-00068).';

-- Upsert every day. fy_start_month is the only setting.
WITH setting AS (
    SELECT 1 AS fy_start_month                      -- 1 = January
),
days AS (
    SELECT d::date AS calendar_date
    FROM generate_series(DATE '2025-01-01', DATE '2035-12-31', INTERVAL '1 day') AS g(d)
),
names AS (
    SELECT
        ARRAY['January','February','March','April','May','June','July','August',
              'September','October','November','December'] AS month_en,
        ARRAY['Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos',
              'Eylül','Ekim','Kasım','Aralık'] AS month_tr,
        ARRAY['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'] AS day_en,
        ARRAY['Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar'] AS day_tr
),
calc AS (
    SELECT
        d.calendar_date,
        EXTRACT(YEAR  FROM d.calendar_date)::smallint  AS year,
        EXTRACT(MONTH FROM d.calendar_date)::smallint  AS month,
        EXTRACT(ISODOW FROM d.calendar_date)::smallint AS day_of_week,
        s.fy_start_month
    FROM days d CROSS JOIN setting s
)
INSERT INTO core.calendar_date AS t (
    calendar_date, date_id, year, quarter, month, month_name_en, month_name_tr,
    day_of_month, day_of_year, day_of_week, day_name_en, day_name_tr, is_weekend,
    week_start_date, iso_week, iso_year,
    financial_year, financial_quarter, financial_month,
    year_month, iso_week_label
)
SELECT
    c.calendar_date,
    (c.year * 10000 + c.month * 100 + EXTRACT(DAY FROM c.calendar_date))::integer,
    c.year,
    ((c.month - 1) / 3 + 1)::smallint,
    c.month,
    n.month_en[c.month],
    n.month_tr[c.month],
    EXTRACT(DAY FROM c.calendar_date)::smallint,
    EXTRACT(DOY FROM c.calendar_date)::smallint,
    c.day_of_week,
    n.day_en[c.day_of_week],
    n.day_tr[c.day_of_week],
    c.day_of_week IN (6, 7),
    (c.calendar_date - (c.day_of_week - 1))::date,
    EXTRACT(WEEK    FROM c.calendar_date)::smallint,
    EXTRACT(ISOYEAR FROM c.calendar_date)::smallint,
    (CASE WHEN c.fy_start_month = 1 OR c.month < c.fy_start_month
          THEN c.year ELSE c.year + 1 END)::smallint,
    ((((c.month - c.fy_start_month + 12) % 12)) / 3 + 1)::smallint,
    (((c.month - c.fy_start_month + 12) % 12) + 1)::smallint,
    c.year::text || '-' || lpad(c.month::text, 2, '0'),
    EXTRACT(ISOYEAR FROM c.calendar_date)::int::text || '-W'
        || lpad(EXTRACT(WEEK FROM c.calendar_date)::int::text, 2, '0')
FROM calc c CROSS JOIN names n
ON CONFLICT (calendar_date) DO UPDATE SET
    date_id           = EXCLUDED.date_id,
    year              = EXCLUDED.year,
    quarter           = EXCLUDED.quarter,
    month             = EXCLUDED.month,
    month_name_en     = EXCLUDED.month_name_en,
    month_name_tr     = EXCLUDED.month_name_tr,
    day_of_month      = EXCLUDED.day_of_month,
    day_of_year       = EXCLUDED.day_of_year,
    day_of_week       = EXCLUDED.day_of_week,
    day_name_en       = EXCLUDED.day_name_en,
    day_name_tr       = EXCLUDED.day_name_tr,
    is_weekend        = EXCLUDED.is_weekend,
    week_start_date   = EXCLUDED.week_start_date,
    iso_week          = EXCLUDED.iso_week,
    iso_year          = EXCLUDED.iso_year,
    financial_year    = EXCLUDED.financial_year,
    financial_quarter = EXCLUDED.financial_quarter,
    financial_month   = EXCLUDED.financial_month,
    year_month        = EXCLUDED.year_month,
    iso_week_label    = EXCLUDED.iso_week_label;

-- Read access for the reporting role. The default privileges already do this when the
-- script runs as postgres; the explicit grant covers any other way of running it.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mcp_reader') THEN
        GRANT SELECT ON core.calendar_date TO mcp_reader;
    END IF;
END $$;

-- Pre-commit check: one row. Every column except the three samples must say what the
-- expected value is. Match: run COMMIT;  otherwise: run ROLLBACK;
SELECT
    count(*)                                                   AS days,            -- expect 4017
    min(calendar_date)                                         AS first_day,       -- expect 2025-01-01
    max(calendar_date)                                         AS last_day,        -- expect 2035-12-31
    (max(calendar_date) - min(calendar_date) + 1) = count(*)   AS no_gaps,         -- expect true
    bool_and(EXTRACT(ISODOW FROM week_start_date) = 1)         AS weeks_start_monday, -- expect true
    bool_and(week_start_date <= calendar_date
             AND calendar_date - week_start_date <= 6)         AS week_start_in_range, -- expect true
    count(*) FILTER (WHERE calendar_date = DATE '2028-02-29')  AS leap_day_2028,   -- expect 1
    count(*) FILTER (WHERE financial_year <> year)             AS fy_differs_from_year, -- expect 0 while the start month is 1
    max(financial_month)                                       AS max_fin_month,   -- expect 12
    max(iso_week)                                              AS max_iso_week,    -- expect 53
    max(CASE WHEN calendar_date = DATE '2026-01-01' THEN year_month || ' / ' || iso_week_label END) AS labels_2026_01_01, -- expect 2026-01 / 2026-W01
    max(CASE WHEN calendar_date = DATE '2027-01-01' THEN year_month || ' / ' || iso_week_label END) AS labels_2027_01_01, -- expect 2027-01 / 2026-W53
    -- Samples are written with leading zeros (year-month-day, ISO year-W-week) so no value can be misread.
    max(CASE WHEN calendar_date = DATE '2026-12-24'
             THEN day_name_en || ', ISO week ' || iso_year || '-W' || lpad(iso_week::text, 2, '0') END) AS sample_2026_12_24, -- expect Thursday, ISO week 2026-W52
    max(CASE WHEN calendar_date = DATE '2026-01-01'
             THEN day_name_en || ', ISO week ' || iso_year || '-W' || lpad(iso_week::text, 2, '0') END) AS sample_2026_01_01, -- expect Thursday, ISO week 2026-W01
    max(CASE WHEN calendar_date = DATE '2027-01-01'
             THEN day_name_en || ', ISO week ' || iso_year || '-W' || lpad(iso_week::text, 2, '0') END) AS sample_2027_01_01  -- expect Friday, ISO week 2026-W53
FROM core.calendar_date;
