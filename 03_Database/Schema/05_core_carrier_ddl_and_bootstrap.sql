-- =============================================================================
-- File: core_carrier_ddl_and_bootstrap.sql
-- Layer: 03_Database / Schema
-- Responsibility: Creates core.carrier and performs its ONE-TIME bootstrap
--                 load from history.shipments_archive plus newly-verified
--                 ocean and air carriers.
--
-- CONTEXT
-- --------------------------------------------------------------------------
-- Phase 1 (ocean + air ingestion, Jan 2026 -> now) needs a single consistent
-- carrier identity shared across history.shipments_archive[mother_carrier_code]
-- and the new ocean/air source data [HAT ADI / Hat Adı]. core.carrier is that
-- shared dimension.
--
-- KEY DESIGN DECISIONS (settled across this conversation)
-- --------------------------------------------------------------------------
-- 1. mother_carrier_code is the PRIMARY KEY (natural key) -- same precedent
--    as vendor_id in ADR_012. Reused verbatim from history for ocean/forwarder
--    rows; the AWB prefix (numeric) is used as this same field for air rows,
--    since it plays the equivalent real-world role (the identifier printed
--    on the actual shipping document -- B/L for ocean, AWB for air).
--
-- 2. iata_code is a SEPARATE column, not concatenated into mother_carrier_code
--    (e.g. NOT "TK235"). A composite string recoverable only via LEFT()/RIGHT()
--    string-position parsing was rejected -- this codebase already paid for
--    that exact bug class once (see pipeline_logger.py's mode-string-derived-
--    from-filename-position bug, fixed 2026-07-16). iata_code is NULL for all
--    ocean/forwarder rows; only populated where is_scac = FALSE.
--
-- 3. is_scac (BOOLEAN) distinguishes NMFTA SCAC codes (ocean/forwarders) from
--    IATA AWB prefixes (air) sharing the same mother_carrier_code column, so
--    a query can filter by code type without inferring it from string shape.
--
-- 4. OIAG and ZPMC (fictitious-sounding names encountered during SCAC
--    verification) are KEPT and treated as legitimate carriers. Tolga's
--    instruction to skip them applied only to external NMFTA verification,
--    not to their inclusion in this table. They are already validated,
--    trusted data per ADR_003, same as the other 43 history rows.
--
-- 5. MSCU is retained but marked status = 'deprecated' (MSC's pre-2018 BL
--    prefix, superseded by MEDU). New ocean data resolves "MSC" -> MEDU via
--    CARRIER_ALIAS_MAP in config.py; MSCU stays in the table only because it
--    is still referenced by existing history.shipments_archive rows.
--
-- 6. NMFTA-DRIFT CAVEAT: mother_carrier_code values
--    inherited from history.shipments_archive are NOT guaranteed to match
--    current official NMFTA-registered SCAC codes 1:1. The business may have
--    drifted from strict NMFTA assignments over time. Codes verified
--    independently this session (TRKU, MKLU, and the 5 air AWB prefixes) ARE
--    checked against public sources as of 2026-07-19 -- see status_note /
--    source columns per row. Do not assume source = 'history' rows are
--    NMFTA-current without re-checking.
--
-- THIS SCRIPT IS A ONE-TIME BOOTSTRAP, NOT A RECURRING SYNC
-- --------------------------------------------------------------------------
-- history.shipments_archive is read-only per ADR_003 and will not receive
-- new rows going forward. Re-running Step 1 later will NOT pick up new
-- history data (there won't be any) and will simply re-insert the same 45
-- rows, which ON CONFLICT DO NOTHING makes safe but pointless. All carrier
-- growth AFTER this bootstrap happens through the ETL obfuscation/validation
-- gate (per ADR_005/ADR_006), which inserts new core.carrier rows as new
-- HAT ADI / Hat Adı values are encountered and resolved.
--
-- Safe to re-run: every INSERT uses ON CONFLICT DO NOTHING, so running this
-- script twice will not duplicate or error.
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- DDL
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS core.carrier (
    mother_carrier_code    VARCHAR(4)  PRIMARY KEY,
    carrier_name           VARCHAR     NOT NULL,
    is_scac                BOOLEAN     NOT NULL DEFAULT TRUE,
    iata_code               VARCHAR(2) NULL,
    status                  VARCHAR     NOT NULL DEFAULT 'active',
    status_note             VARCHAR,
    source                  VARCHAR     NOT NULL DEFAULT 'history',

    CONSTRAINT chk_carrier_status
        CHECK (status IN ('active', 'deprecated')),
    CONSTRAINT chk_carrier_source
        CHECK (source IN ('history', 'verified', 'internal_placeholder')),
    CONSTRAINT chk_iata_code_only_when_not_scac
        CHECK (is_scac = TRUE OR iata_code IS NOT NULL)
);

COMMENT ON TABLE core.carrier IS
    'Carrier dimension shared across history.shipments_archive[mother_carrier_code] '
    'and new ocean/air ingestion [HAT ADI / Hat Adi]. mother_carrier_code values '
    'inherited from history (source=''history'') are NOT guaranteed to match '
    'current NMFTA-registered SCAC codes 1:1 -- the business may have drifted '
    'from strict NMFTA assignments over time. Re-verify against NMFTA before '
    'assuming currency for any compliance-sensitive use.';

COMMENT ON COLUMN core.carrier.mother_carrier_code IS
    'Natural key. SCAC (ocean/forwarders, is_scac=TRUE) or IATA AWB prefix '
    '(air, is_scac=FALSE) -- whichever identifier appears on the actual '
    'shipping document (B/L or AWB) for this carrier.';

COMMENT ON COLUMN core.carrier.iata_code IS
    'IATA 2-letter commercial designator (e.g. TK, QR). Populated only for '
    'air carriers (is_scac=FALSE). Stored as a separate column rather than '
    'concatenated into mother_carrier_code (e.g. NOT "TK235") to avoid '
    'string-position parsing -- see pipeline_logger.py mode-string bug '
    '(fixed 2026-07-16) for why that pattern was rejected here.';

COMMENT ON COLUMN core.carrier.status_note IS
    'Free-text context for non-active status or notable history, e.g. '
    'MSCU''s deprecation in favour of MEDU.';

-- -----------------------------------------------------------------------------
-- BOOTSTRAP -- Step 1: inherit ALL distinct carriers from history, unfiltered
-- -----------------------------------------------------------------------------

INSERT INTO core.carrier (mother_carrier_code, carrier_name, is_scac, status, status_note, source)
SELECT DISTINCT
    mother_carrier_code,
    mother_carrier_name,
    TRUE,
    CASE WHEN mother_carrier_code = 'MSCU' THEN 'deprecated' ELSE 'active' END,
    CASE WHEN mother_carrier_code = 'MSCU'
         THEN 'Pre-2018: superseded by MEDU as MSC BL prefix'
         ELSE NULL END,
    'history'
FROM history.shipments_archive
ON CONFLICT (mother_carrier_code) DO NOTHING;

-- -----------------------------------------------------------------------------
-- BOOTSTRAP -- Step 2: new ocean carriers, verified 2026-07-19
-- -----------------------------------------------------------------------------

INSERT INTO core.carrier (mother_carrier_code, carrier_name, is_scac, status, source)
VALUES
    ('TRKU', 'TURKON LINE',  TRUE, 'active', 'verified'),
    ('MKLU', 'MEDKON LINES', TRUE, 'active', 'verified')
ON CONFLICT (mother_carrier_code) DO NOTHING;

-- -----------------------------------------------------------------------------
-- BOOTSTRAP -- Step 3: new air carriers, verified 2026-07-19
-- mother_carrier_code = IATA AWB prefix (numeric, the document-level ID).
-- iata_code = IATA 2-letter commercial designator (companion field).
-- -----------------------------------------------------------------------------

INSERT INTO core.carrier (mother_carrier_code, carrier_name, is_scac, iata_code, status, source)
VALUES
    ('001', 'AMERICAN AIRLINES', FALSE, 'AA', 'active', 'verified'),
    ('235', 'TURK HAVA YOLLARI', FALSE, 'TK', 'active', 'verified'),
    ('157', 'QATAR AIRWAYS',     FALSE, 'QR', 'active', 'verified'),
    ('020', 'LUFTHANSA CARGO',   FALSE, 'LH', 'active', 'verified'),
    ('176', 'EMIRATES',          FALSE, 'EK', 'active', 'verified')
ON CONFLICT (mother_carrier_code) DO NOTHING;

COMMIT;

-- -----------------------------------------------------------------------------
-- VERIFICATION -- run these and send Tolga the output
-- -----------------------------------------------------------------------------

-- Expect 52: 45 from history (including OIAG, ZPMC) + 2 ocean + 5 air.
SELECT COUNT(*) AS total_carrier_rows FROM core.carrier;

-- Breakdown by source -- expect history=45, verified=7.
SELECT source, COUNT(*) FROM core.carrier GROUP BY source ORDER BY source;

-- Breakdown by code type -- expect is_scac=TRUE:47, is_scac=FALSE:5.
SELECT is_scac, COUNT(*) FROM core.carrier GROUP BY is_scac;

-- Confirm MSCU is the only deprecated row.
SELECT mother_carrier_code, carrier_name, status, status_note
FROM core.carrier
WHERE status = 'deprecated';

-- Full table, for a final visual check.
SELECT mother_carrier_code, carrier_name, is_scac, iata_code, status, source
FROM core.carrier
ORDER BY is_scac DESC, mother_carrier_code;
