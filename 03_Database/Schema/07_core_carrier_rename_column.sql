-- =============================================================================
-- File: core_carrier_rename_column.sql
-- Layer: 03_Database / Schema
-- Responsibility: Renames core.carrier.mother_carrier_code -> carrier_code.
--
-- WHY
-- --------------------------------------------------------------------------
-- "mother_carrier_code" was inherited from history.shipments_archive's own
-- column name (mother_carrier_code / mother_carrier_name, per ADR_011
-- section 4.6 "Carrier (Mother Vessel / Air Equivalent)"). core.carrier's
-- actual contents are broader than that name implies: it holds SCAC codes
-- for feeder vessels and freight forwarders, AND IATA AWB prefixes for
-- airlines -- not just mother-vessel codes. carrier_code accurately
-- describes the full scope of what the column holds in THIS table.
--
-- history.shipments_archive.mother_carrier_code is NOT renamed -- that
-- table is untouched by this script and its column name remains accurate
-- to what it always described (the field as it appeared on the original
-- shipping document / source system). The two tables having different
-- column names for a related concept is intentional, not an inconsistency:
-- core.carrier's name describes what THIS table contains; history's name
-- describes what THAT table contains. Same naming-accuracy principle
-- already applied elsewhere in this schema (customer_discharge_port,
-- core.location, payment_term_days).
--
-- PostgreSQL comments (COMMENT ON COLUMN) are attached by column position,
-- not by name, so the existing column-level comment carries over
-- automatically and needs no separate re-statement. The table-level
-- comment IS reissued below, since its wording explicitly referenced the
-- old column name and is worth keeping precise.
--
-- IMPACT ON CODE OUTSIDE THIS DATABASE
-- --------------------------------------------------------------------------
-- Nothing in the database references this column by name yet (no fact
-- table exists). Outside the database: when OCEAN_CARRIER_ALIAS_MAP /
-- AIR_CARRIER_ALIAS_MAP are actually added to config.py during obfuscation
-- work, make sure any comments there refer to "carrier_code", not
-- "mother_carrier_code" -- those maps don't exist in config.py yet, so
-- there's nothing to retroactively fix, just something to get right the
-- first time.
--
-- NOT safely re-runnable: running this twice will fail on the second run
-- with "column mother_carrier_code does not exist" -- a loud, harmless
-- error, not silent data corruption. Only run once.
-- =============================================================================

BEGIN;

ALTER TABLE core.carrier
    RENAME COLUMN mother_carrier_code TO carrier_code;

COMMENT ON TABLE core.carrier IS
    'Carrier dimension shared across history.shipments_archive[mother_carrier_code] '
    'and new ocean/air ingestion [HAT ADI / Hat Adi]. This table''s carrier_code '
    'column corresponds to history.shipments_archive.mother_carrier_code by value '
    '(same codes), but is named more broadly here since it also holds IATA AWB '
    'prefixes for airlines -- not just ocean mother-vessel/feeder codes. Values '
    'inherited from history (source=''history'') are NOT guaranteed to match '
    'current NMFTA-registered SCAC codes 1:1 -- the business may have drifted '
    'from strict NMFTA assignments over time. Re-verify against NMFTA before '
    'assuming currency for any compliance-sensitive use.';

COMMIT;

-- -----------------------------------------------------------------------------
-- VERIFICATION
-- -----------------------------------------------------------------------------

-- Confirm the new column name exists and the old one is gone.
SELECT column_name, data_type, character_maximum_length
FROM information_schema.columns
WHERE table_schema = 'core' AND table_name = 'carrier'
ORDER BY ordinal_position;

-- Spot-check: data itself is untouched, only the column name changed.
SELECT carrier_code, carrier_name, is_scac, iata_code, is_canonical, status
FROM core.carrier
ORDER BY carrier_name
LIMIT 5;
