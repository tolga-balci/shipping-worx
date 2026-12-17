-- =============================================================================
-- File: core_carrier_add_is_canonical.sql
-- Layer: 03_Database / Schema
-- Responsibility: Adds is_canonical to core.carrier and backfills it, based on
--                 the empirical ocean/air usage breakdown queried directly
--                 from history.shipments_archive on 2026-07-19.
--
-- PREREQUISITE
-- --------------------------------------------------------------------------
-- core.carrier must already exist and be bootstrapped (52 rows) via
-- core_carrier_ddl_and_bootstrap.sql. This script does NOT recreate the
-- table or re-run the bootstrap inserts -- it only adds and backfills one
-- new column on the existing table.
--
-- WHY THIS COLUMN EXISTS
-- --------------------------------------------------------------------------
-- Five carriers have multiple mother_carrier_code values in history:
-- DHL, DSV, DB SCHENKER, KUEHNE & NAGEL, SAVINO DEL BENE. Querying
-- history.shipments_archive directly (grouped by code + shipment_mode)
-- showed these are NOT a clean ocean/air split for most of them:
--
--   DHL            -- clean split: DGIE/DHLG = ocean-only, DHLC = air-only
--   DSV            -- ocean-only across ALL 3 codes (DASC, DSGM, DSVF).
--                     Zero air history exists for DSV under any code.
--   DB SCHENKER    -- DBSC used on BOTH modes heavily (11,393 air / 11,138
--                     ocean); SHKK is a marginal ocean-only code (47 rows).
--   KUEHNE & NAGEL -- KHNA used on BOTH modes heavily (1,098 air / 14,700
--                     ocean); KHNN is a marginal ocean-only code (22 rows).
--   SAVINO DEL BENE-- SDBE is the (small) ocean-dominant code; SDBJ is a
--                     tiny both-modes code (1 air, 3 ocean).
--
-- is_canonical marks, per carrier, which code(s) are the "correct" code to
-- resolve NEW ocean/air data to via OCEAN_CARRIER_ALIAS_MAP /
-- AIR_CARRIER_ALIAS_MAP in config.py. It does NOT alter any existing
-- history.shipments_archive row -- history stays exactly as-is per ADR_003
-- until/unless the business explicitly decides to retroactively correct it,
-- which is a separate, not-yet-made decision.
--
-- DSV DELIBERATELY HAS NO CANONICAL AIR CODE
-- --------------------------------------------------------------------------
-- Per Tolga's decision (2026-07-19): unprecedented carrier/mode combinations
-- are handled in the obfuscation stage, not by silently picking one of DSV's
-- three existing (all-ocean) codes. AIR_CARRIER_ALIAS_MAP in config.py has
-- no DSV entry, so if "DSV" appears in air Hat Adi text, it hard-fails
-- validation for manual review -- same generic unmapped-alias behaviour
-- ADR_005/006 already mandate, no special-case logic required.
--
-- Safe to re-run: ADD COLUMN uses IF NOT EXISTS, UPDATE is idempotent.
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- DDL — add the column (defaults every existing row to TRUE)
-- -----------------------------------------------------------------------------

ALTER TABLE core.carrier
    ADD COLUMN IF NOT EXISTS is_canonical BOOLEAN NOT NULL DEFAULT TRUE;

COMMENT ON COLUMN core.carrier.is_canonical IS
    'TRUE = this is the code new ocean/air data should resolve to for this '
    'carrier/mode, per OCEAN_CARRIER_ALIAS_MAP / AIR_CARRIER_ALIAS_MAP in '
    'config.py. FALSE = a minor/marginal historical variant, kept in the '
    'table for referential integrity with existing history.shipments_archive '
    'rows but not used as an ETL resolution target. Backfilled 2026-07-19 '
    'from empirical mode-usage counts in history.shipments_archive; see '
    'this script''s header comment for the underlying numbers.';

-- -----------------------------------------------------------------------------
-- BACKFILL — mark the six marginal/minor codes as non-canonical.
-- Every other row keeps the column default (TRUE) -- including DHLC, which
-- is canonical for DHL-air despite being a "secondary" DHL code overall.
-- -----------------------------------------------------------------------------

UPDATE core.carrier
SET is_canonical = FALSE
WHERE mother_carrier_code IN (
    'DHLG',   -- DHL: ocean-only, marginal (9 rows) -- DGIE is ocean-canonical
    'DASC',   -- DSV: ocean-only, marginal (30 rows) -- DSVF is ocean-canonical
    'DSGM',   -- DSV: ocean-only, marginal (5 rows)  -- DSVF is ocean-canonical
    'SHKK',   -- DB SCHENKER: ocean-only, marginal (47 rows) -- DBSC is canonical, both modes
    'KHNN',   -- KUEHNE & NAGEL: ocean-only, marginal (22 rows) -- KHNA is canonical, both modes
    'SDBJ'    -- SAVINO DEL BENE: marginal both-modes (4 rows total) -- SDBE is ocean-canonical
);

COMMIT;

-- -----------------------------------------------------------------------------
-- VERIFICATION -- run these and confirm before moving on
-- -----------------------------------------------------------------------------

-- Expect 6 FALSE rows, 46 TRUE rows (52 total).
SELECT is_canonical, COUNT(*) FROM core.carrier GROUP BY is_canonical;

-- Full picture, one row per code, grouped by carrier for easy eyeballing.
SELECT
    carrier_name,
    mother_carrier_code,
    is_scac,
    is_canonical,
    status
FROM core.carrier
ORDER BY carrier_name, is_canonical DESC, mother_carrier_code;

-- Sanity check: every carrier_name with >1 row should have AT LEAST one
-- is_canonical = TRUE row (nothing should be left with zero valid resolution
-- target).
SELECT carrier_name, COUNT(*) AS total_codes,
       COUNT(*) FILTER (WHERE is_canonical) AS canonical_codes
FROM core.carrier
GROUP BY carrier_name
HAVING COUNT(*) FILTER (WHERE is_canonical) = 0;
-- Expect ZERO rows returned. If this returns anything, a carrier has been
-- left with no canonical resolution target -- stop and fix before proceeding.
