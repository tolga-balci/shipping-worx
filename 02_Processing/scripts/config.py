"""
File: config.py  (lives in 02_Processing/scripts/)
Layer: 00_Infrastructure / Configuration
Responsibility: Single source of truth for every path, name, schema definition,
                and configurable value in the ShippingWorx pipeline.

HOW THIS FILE WORKS — the foundation concept
---------------------------------------------
The on-disk layout has TWO distinct levels that paths need to anchor to —
not one. This was discovered 2026-07-16 by checking the real filesystem via
the Filesystem connector, after an earlier fix (SCRIPTS_DIR.parent.parent)
turned out to only be half-right: it correctly reached the Shipping-Worx
root for 06_Datasets, but broke logs/data/docs, which actually
live one level shallower, directly inside 02_Processing/.

    SCRIPTS_DIR     — the folder where this file (config.py) lives.
                       Path(__file__).parent — always correct regardless
                       of where the application is installed.

    PROCESSING_DIR  — one level up from SCRIPTS_DIR.
                       This is 02_Processing/. logs/, data/, docs/, and
                       phase0_output/ all live directly inside THIS
                       folder, not inside the Shipping-Worx root.

    ROOT_DIR        — one level up from PROCESSING_DIR (two up from
                       SCRIPTS_DIR). This is the Shipping-Worx/ root.
                       The top-level numbered folders (01_Ingestion,
                       06_Datasets, 03_Database, 04_Exports,
                       07_Documentation, ...) hang off THIS, not off
                       PROCESSING_DIR.

Visually (current as of 2026-07-19 — see ADR_008/ADR_010 amendments):

    Shipping-Worx/                     <- ROOT_DIR       = SCRIPTS_DIR.parent.parent
    ├── 01_Ingestion/                  <- hangs off ROOT_DIR
    │   └── Raw/
    │       ├── ocean/
    │       │   ├── incoming/          (-> SOURCE_OCEAN — symlink to the
    │       │   │                          external source project; treated
    │       │   │                          as read-only from this side)
    │       │   ├── processed/         (-> OCEAN_PROCESSED — real local folder)
    │       │   └── failed/            (-> OCEAN_FAILED — real local folder)
    │       └── air/
    │           ├── incoming/          (-> SOURCE_AIR — symlink, same as ocean)
    │           ├── processed/         (-> AIR_PROCESSED)
    │           └── failed/            (-> AIR_FAILED)
    ├── 02_Processing/                 <- PROCESSING_DIR = SCRIPTS_DIR.parent
    │   ├── data/                      (-> DATA_ROOT)
    │   ├── docs/                      (-> DOCS_DIR)
    │   ├── logs/                      (-> LOG_DIR)
    │   ├── obfuscation/               (-> OBFUSCATION_DIR — conversion tables;
    │   │                                  wired up 2026-07-20, see the
    │   │                                  OBFUSCATION section below)
    │   ├── phase0_output/             (-> PHASE0_OUTPUT_DIR)
    │   ├── phase1_output/             (-> PHASE1_OUTPUT_DIR — added 2026-07-20)
    │   └── scripts/                   <- SCRIPTS_DIR = Path(__file__).parent
    │       └── config.py              <- this file
    └── 06_Datasets/                   reference/controlled datasets only —
                                        no live ingestion path lives here
                                        as of 2026-07-19 (see HISTORY note below)

HISTORY (2026-07-19 restructuring):
  - Source files were previously read directly from 06_Datasets/Source Files/
    {ocean,air}, itself symlinked to the external source project. That
    folder is ADR_010's reference-data zone, not a live ingestion path —
    the two responsibilities were separated. Live ingestion now lives
    under 01_Ingestion/Raw/ (see ADR_008 amendment, 2026-07-19).
  - Phase 0 output previously landed directly in 06_Datasets/ root
    (2026-07-16 decision). Moved to 02_Processing/phase0_output/ for the
    same reason — it's a mid-pipeline transformation artifact, not a
    reference dataset.
  - A second, empty "06_Datasets/Source Files/ocean" that had been sitting
    nested inside 02_Processing (distinct from the real, now-retired
    symlinked one) has been deleted — it was never read by this file.
  - The unrelated, orphaned 02_Processing/database/ folder — a leftover
    from a previous project's SQLite file, whose DB_DIR/SQLITE_PATH
    constants were already removed from this file on 2026-07-16 — has
    also now been deleted (2026-07-19). Nothing in this file has
    referenced it since the 2026-07-16 removal.

All PROCESSING_DIR-based paths are built as PROCESSING_DIR / "folder_name".
All ROOT_DIR-based paths are built as ROOT_DIR / "folder_name" / "optional_subfolder".
Moving the entire ShippingWorx/ folder to any location requires ZERO changes here.
Moving config.py to a different depth relative to either anchor DOES require
updating the .parent chain below to match.

WHEN THE SOURCE FILE SCHEMA CHANGES
--------------------------------------
Open this file and go to the SCHEMA section below.

  New column appeared in source file:
      → Add to EXPECTED_COLUMNS
      → Add to OPTIONAL_COLUMNS if older files will not have it
      → If it has a type, add to INTEGER_COLS / DATE_COLS / FLOAT_COLS

  Expected column missing permanently from source file:
      → Remove from EXPECTED_COLUMNS (and its type list and OPTIONAL_COLUMNS)

  Column was renamed in source file (same data, different header text):
      → Add the new raw header name to HEADER_ALIAS_MAP in transform_engine.py
      → Do NOT change EXPECTED_COLUMNS (the canonical name stays the same)

  Header row moved (source file now has more/fewer title rows):
      → Pipeline logs a WARNING and adjusts automatically.
        Update EXPECTED_HEADER_ROW_INDEX here to silence the warning.

Schema change policy:
  - Missing REQUIRED column  → pipeline stops immediately (CRITICAL)
  - Missing OPTIONAL column  → filled with null, pipeline continues (WARNING)
  - Unexpected column        → pipeline stops immediately (CRITICAL)
  - Data type mismatch       → pipeline stops immediately (CRITICAL)

HOW LOG FILES ARE NAMED
------------------------
Each pipeline run produces one log file:
    pipeline-YYYY-MM-DD-HH-MM-to-YYYY-MM-DD-HH-MM.log
    (first timestamp = run start, second = run end)

During the run the file is named:
    pipeline-YYYY-MM-DD-HH-MM-to-PENDING.log
and renamed to the final form when the run completes.

The error log is a single append-only file:
    pipeline-error-log.csv
Each row carries Run_Start and Run_End timestamps so errors can be
correlated to the matching log file without opening every log file.
"""

import csv
from pathlib import Path

# =============================================================================
# DIRECTORY ANCHORS
# Two anchors, not one — see the module docstring above for why.
# =============================================================================

SCRIPTS_DIR     = Path(__file__).parent.resolve()   # .../Shipping-Worx/02_Processing/scripts/
PROCESSING_DIR  = SCRIPTS_DIR.parent                 # .../Shipping-Worx/02_Processing/
ROOT_DIR        = PROCESSING_DIR.parent              # .../Shipping-Worx/


# =============================================================================
# SOURCE FILES
#
# Aligned to ADR_010/ADR_008 (amended 2026-07-19):
#     01_Ingestion/
#     └── Raw/
#         ├── ocean/
#         │   ├── incoming/   <- SYMLINK to the external source project's
#         │   │                  ocean folder (shared, read-only from
#         │   │                  Shipping-Worx's side — never written or
#         │   │                  moved into)
#         │   ├── processed/  <- real local folder. Files land here ONLY after
#         │   │                  a full run succeeds INCLUDING the DB write —
#         │   │                  this folder is the definition-B "confirmed in
#         │   │                  Postgres" signal, not just "parsed OK".
#         │   └── failed/     <- real local folder. Corrupt/unreadable files
#         │                      move here immediately. Files that trigger a
#         │                      PipelineValidationError (schema drift) are
#         │                      deliberately NOT moved here — they stay in
#         │                      incoming/ to force manual intervention before
#         │                      any further runs proceed. See ADR_008 §2B.
#         └── air/            <- same three-folder pattern
#
# HISTORY: prior to 2026-07-19 this pointed at 06_Datasets/Source Files/
# {ocean,air}, symlinked directly. That location was ADR_010's "reference
# data" zone doing double duty as a live ingestion path — moved here to
# separate the two responsibilities. 06_Datasets/Source Files/ is now
# reserved for actual reference/controlled datasets (UN/LOCODE, etc.),
# per ADR_010's original definition, and is currently empty.
#
# Before that (prior to 2026-07-16), this file pointed at
# ROOT_DIR / "sources" / "ocean" (a flat layout inherited from a previous,
# differently-structured project). That path never matched ADR_010 either.
# =============================================================================

INGESTION_RAW_DIR = ROOT_DIR / "01_Ingestion" / "Raw"

SOURCE_OCEAN     = INGESTION_RAW_DIR / "ocean" / "incoming"
OCEAN_PROCESSED  = INGESTION_RAW_DIR / "ocean" / "processed"
OCEAN_FAILED     = INGESTION_RAW_DIR / "ocean" / "failed"

SOURCE_AIR       = INGESTION_RAW_DIR / "air" / "incoming"
AIR_PROCESSED    = INGESTION_RAW_DIR / "air" / "processed"
AIR_FAILED       = INGESTION_RAW_DIR / "air" / "failed"


# =============================================================================
# PHASE 0 OUTPUT — flat, consolidated Excel file (pre-obfuscation)
#
# Phase 0 does not write to a database. It produces one flat Excel
# workbook, ready for Phase 1 (obfuscation).
#
# Lands in 02_Processing/phase0_output/ (amended 2026-07-19) — this is a
# mid-pipeline transformation artifact, not a reference dataset, so it
# belongs under 02_Processing (ADR_009/010's "Parsing, transformation,
# ETL pipelines" layer), not 06_Datasets. Originally placed directly in
# 06_Datasets/ root per a 2026-07-16 decision — moved out once that
# folder was confirmed reference-data-only per ADR_010 (see ADR_010
# amendment, 2026-07-19).
# =============================================================================

PHASE0_OUTPUT_DIR        = PROCESSING_DIR / "phase0_output"
PHASE0_OCEAN_FILE_PREFIX = "Ocean"
PHASE0_AIR_FILE_PREFIX   = "Air"


# =============================================================================
# PHASE 1 OUTPUT — obfuscated Excel workbook (post Phase 0, pre BI load)
#
# Reads from PHASE0_OUTPUT_DIR, writes one flat, obfuscated workbook per
# transport mode. Lands in 02_Processing/phase1_output/ — same rationale as
# PHASE0_OUTPUT_DIR: a mid-pipeline transformation artifact, not a reference
# dataset (ADR_009/010's "Parsing, transformation, ETL pipelines" layer).
# =============================================================================

PHASE1_OUTPUT_DIR = PROCESSING_DIR / "phase1_output"


# =============================================================================
# OBFUSCATION (Phase 1 input) — conversion tables and target columns
#
# OBFUSCATION_DIR holds the conversion tables that map real-world names to
# their anonymised IDs. Two tables exist today, each covering a DISJOINT
# set of columns — do not conflate them:
#
#   VENDOR_CONVERSION_FILE   -> core.vendors.  Covers columns where ERP
#                                (the source system) recorded the shipping
#                                company acting as sender/biller — i.e. the
#                                Turkish exporter side of the shipment.
#   CUSTOMER_CONVERSION_FILE -> core.customers. Covers ALICI (the receiving
#                                buyer, typically the end customer abroad —
#                                [customer], [customer], [customer]-B, etc.). A vendor
#                                name and a customer name are never the same
#                                entity in this dataset; their columns and
#                                conversion tables must stay separate.
#
# Each conversion table is a two-column ';'-delimited, UTF-8-BOM CSV — this
# is Excel's default CSV export encoding on Turkish-locale Windows, and is
# what every table under obfuscation/ uses today:
#   erp_vendor_name;vendor_id       (VENDOR_CONVERSION_FILE)
#   Customer Name;Customer ID        (CUSTOMER_CONVERSION_FILE — different
#                                      header names; see CUSTOMER_KEY_COL /
#                                      CUSTOMER_VAL_COL below)
#
# STATUS (2026-07-20): VENDOR_OBFUSCATION_COLUMNS is live, wired into
# run_phase1_obfuscation.py via obfuscation_engine.apply_vendor_obfuscation().
# CUSTOMER_OBFUSCATION_COLUMNS is defined here but not yet consumed by any
# obfuscation_engine.py function — ALICI is the next field being wired up.
#
# SUPERSEDES: 02_Processing/obfuscation/Final_Data_Obfuscation-OfficeScript.ts
# (prefix/substring matching against a hardcoded name->ID dict, run manually
# inside Excel). Retired 2026-07-20 in favor of this exact-match,
# conversion-table-driven approach, run as part of the Python pipeline. The
# .ts file is left in place for reference but is no longer executed by
# anything in this pipeline.
# =============================================================================

OBFUSCATION_DIR = PROCESSING_DIR / "obfuscation"

VENDOR_CONVERSION_FILE = "ConversionTable-ERPVendorName.csv"
VENDOR_KEY_COL = "erp_vendor_name"
VENDOR_VAL_COL = "vendor_id"
VENDOR_OBFUSCATION_COLUMNS = [
    "FATURA KESILEN FIRMA ADI",
    "GONDERICI",
    "MUSTERI ADI",
]

CUSTOMER_CONVERSION_FILE = "ConversionTable-ERPCustomerName.csv"
CUSTOMER_KEY_COL = "Customer Name"
CUSTOMER_VAL_COL = "Customer ID"
CUSTOMER_OBFUSCATION_COLUMNS = [
    "ALICI",
]


# =============================================================================
# YUKLEME GEMISI / vessel name (Phase 1 input) -- SAME-COLUMN obfuscation,
# NOT order-dependent on any other obfuscation step, static hand-curated
# conversion table (like VENDOR_/CUSTOMER_ above, NOT a persisted-
# assignment field like KARSI POZISYON NO/MB-L NO/SEFER NO)
#
# Replaces the vessel name in YUKLEME GEMISI with a decoy vessel name, per
# ConversionTable-ERPVesselName.csv. Real vessel names are individually
# identifiable in their own right (trackable via public AIS/vessel-
# tracking systems), which is why this field is obfuscated at all --
# see the 2026-08-07 pivot away from a messier SEFER-NO-only approach.
#
# WHY A STATIC CURATED TABLE, NOT A PERSISTED ASSIGNMENT (decided
# 2026-08-07): vessels are a bounded, slowly-changing entity set (238
# distinct real vessels across the full 111,906-row history.
# shipments_archive as of that date) -- much closer in kind to vendors
# (156) and customers (35) than to a per-shipment transactional
# identifier like MB/L NO or SEFER NO. A real fleet doesn't grow with
# every shipment the way bookings do, so the deliberate-review workflow
# vendor/customer/carrier already use (hard-fail, then a human adds one
# curated decoy entry) fits better than an auto-generated pool.
#
# THE DECOY NAMING LOGIC ITSELF is NOT mechanical -- it requires real
# per-name judgment, not a formula, which is exactly why a static curated
# table is the right shape for this field. The established pattern
# (documented across three separate research sheets, reconciled
# 2026-08-07): if the real name has a recognizable carrier/line prefix
# (MSC, MAERSK, CMA CGM, ZIM, OOCL, COSCO, NYK, SEASPAN, GSL, NAVIOS,
# ASL, "SAN ___", etc.), the prefix is preserved unchanged -- it's a
# fleet-naming convention shared across many ships, not identifying on
# its own -- and only the distinctive remainder is replaced with a
# different value from the SAME thematic category (e.g. "[vessel]" ->
# "MSC ISABELLA", a different Female Name; "[vessel]" -> "NAPLES
# EXPRESS", a different Italian Port City). If there's no recognizable
# prefix, the WHOLE name is replaced with a different name from the same
# theme. Functional/non-vessel placeholder values already confirmed in
# the source data (e.g. "AIR FREIGHT", "[vessel]", "[vessel]")
# map to themselves -- there's nothing real to anonymize.
#
# SOURCE: ConversionTable-ERPVesselName.csv (287 real vessel names, 0
# decoy collisions) was built 2026-08-07 from three sources: 122 pairs
# reconstructed from a structurally broken Google Sheet and validated
# against history.shipments_archive.mother_vessel_name's own already-
# obfuscated decoy set (122/123 matched -- confirmed this is genuinely
# the same underlying logic, not a coincidence), 164 more pulled from two
# supplementary sheets covering the same established style, and 1 freshly
# generated ([vessel] -> MSC CASSIOPEIA III, Constellation +
# Numeral) after cross-referencing found no existing source for it.
#
# HARD-FAIL POLICY, same as every other static-table step: any real
# vessel name with no entry in the conversion table stops the pipeline,
# so a new decoy can be curated deliberately rather than auto-generated
# or silently skipped.
# =============================================================================

VESSEL_CONVERSION_FILE = "ConversionTable-ERPVesselName.csv"
VESSEL_KEY_COL = "erp_vessel_name"
VESSEL_VAL_COL = "decoy_vessel_name"
VESSEL_OBFUSCATION_COLUMNS = [
    "YUKLEME GEMISI",
]


# =============================================================================
# LOAD PORT (Phase 1 input) -- cross-column obfuscation, ORDER-DEPENDENT
#
# Unlike VENDOR_/CUSTOMER_OBFUSCATION_COLUMNS (each column obfuscated using
# its OWN original text as the lookup key), this step looks up
# LOAD_PORT_KEY_COLUMN's value -- GONDERICI -- and writes the result into a
# DIFFERENT column, LOAD_PORT_TARGET_COLUMN (YUKLEME LIMANI). It maps
# vendor_id -> port_id, not port-name -> port_id.
#
# HARD ORDER DEPENDENCY (new as of 2026-07-20, first exception to the
# "step order never matters" rule stated in obfuscation_engine.py's module
# docstring): GONDERICI must already hold vendor_id (i.e. the vendor step
# must have already run in this same pipeline invocation), not the raw
# vendor name -- LOAD_PORT_CONVERSION_FILE's key column is vendor_id, not
# a name. If the vendor step has not run yet, every row will look like an
# unmapped vendor_id and this step will hard-fail on the entire column.
# obfuscation_engine.OBFUSCATION_STEPS enforces the required order: vendor
# runs before load_port.
#
# KNOWN DATA GAPS as of 2026-07-20 (confirmed against Ocean-20260719.xlsx):
#   - 33 of the 66 distinct vendor_id values that actually appear in
#     GONDERICI have NO row in ConversionTable-VendorLoadPort.csv. Every
#     one of those will hard-fail until the table is completed.
#   - vendor_id 8403 has TWO conflicting rows (port_id 2 / Aliaga and
#     port_id 19 / Oakland) -- load_conversion_table()'s duplicate-key
#     check catches this and refuses to build the mapping at all, so this
#     step cannot even start until that conflict is resolved to one row.
# These are data-quality gaps in the conversion table itself, not bugs in
# this pipeline -- the hard-fail is working as designed by surfacing them.
# =============================================================================

LOAD_PORT_CONVERSION_FILE = "ConversionTable-VendorLoadPortOcean.csv"
LOAD_PORT_KEY_COL = "vendor_id"
LOAD_PORT_VAL_COL = "port_id"
LOAD_PORT_KEY_COLUMN = "GONDERICI"
LOAD_PORT_TARGET_COLUMN = "YUKLEME LIMANI"


# =============================================================================
# DISCHARGE PORT (Phase 1 input) -- cross-column obfuscation, ORDER-DEPENDENT
#
# Same shape as LOAD PORT above, mirrored for the receiving side. Looks up
# DISCHARGE_PORT_KEY_COLUMN's value -- ALICI -- and writes the result into
# DISCHARGE_PORT_TARGET_COLUMN (VARIS LIMANI). Maps customer_id -> port_id,
# not port-name -> port_id.
#
# HARD ORDER DEPENDENCY, same rule as load_port: ALICI must already hold
# customer_id (i.e. the customer step must have already run in this same
# pipeline invocation), not the raw customer name --
# DISCHARGE_PORT_CONVERSION_FILE's key column is customer_id, not a name.
# obfuscation_engine.OBFUSCATION_STEPS enforces the required order:
# customer runs before discharge_port.
#
# SOURCE: built 2026-07-30 directly from core.customer_discharge_port
# (customer_id -> location_id), which already had full coverage for all 34
# customers as of that date -- no known gaps, unlike LOAD_PORT_CONVERSION_FILE
# at its own introduction.
# =============================================================================

DISCHARGE_PORT_CONVERSION_FILE = "ConversionTable-CustomerDischargePortOcean.csv"
DISCHARGE_PORT_KEY_COL = "customer_id"
DISCHARGE_PORT_VAL_COL = "port_id"
DISCHARGE_PORT_KEY_COLUMN = "ALICI"
DISCHARGE_PORT_TARGET_COLUMN = "VARIS LIMANI"


# =============================================================================
# FINAL DESTINATION (Phase 1 input) -- cross-column obfuscation, ORDER-DEPENDENT
#
# Same shape as DISCHARGE PORT above. Looks up FINAL_DESTINATION_KEY_COLUMN's
# value -- ALICI -- and writes the result into FINAL_DESTINATION_TARGET_COLUMN
# (NIHAI VARIS YERI). Maps customer_id -> location_id, not a location NAME ->
# location_id -- and NOT necessarily a port; core.customer_location covers
# inland final destinations (e.g. Ankara, Winnipeg) as well as port cities.
#
# HARD ORDER DEPENDENCY, same rule as discharge_port: ALICI must already hold
# customer_id (the customer step must have already run in this same pipeline
# invocation). FINAL_DESTINATION_CONVERSION_FILE's key column is customer_id,
# not a name.
#
# SOURCE: built 2026-07-30 directly from core.customer_location (customer_id
# -> location_id), which had full coverage for all 34 customers as of that
# date.
# =============================================================================

FINAL_DESTINATION_CONVERSION_FILE = "ConversionTable-CustomerLocation.csv"
FINAL_DESTINATION_KEY_COL = "customer_id"
FINAL_DESTINATION_VAL_COL = "location_id"
FINAL_DESTINATION_KEY_COLUMN = "ALICI"
FINAL_DESTINATION_TARGET_COLUMN = "NIHAI VARIS YERI"


# =============================================================================
# TRANSSHIPMENT PORT (Phase 1 input) -- pair-key obfuscation, ORDER-DEPENDENT,
# NEW COLUMN (not a rename)
#
# Unlike every other cross-column step, this one is keyed on TWO columns at
# once -- YUKLEME LIMANI (load_port_id) and VARIS LIMANI (discharge_port_id)
# -- combined into a single composite lookup key "{load_port_id}_{discharge_
# port_id}", looked up in TRANSSHIPMENT_CONVERSION_FILE, and written into a
# brand-new column, TRANSSHIPMENT_TARGET_COLUMN ("TRANSSHIPMENT PORT").
#
# VARIS ULKESI is deliberately left untouched -- an earlier design considered
# renaming it, but appending a new column instead keeps this step in line
# with every other step's rule of only ever replacing values in columns that
# already exist, never altering the DataFrame's shape. Precedent:
# OFFICE_CODE_COLUMN above already does exactly this (added empty in Phase 0,
# populated in Phase 1).
#
# HARD ORDER DEPENDENCY: this step MUST run after BOTH load_port AND
# discharge_port -- it reads YUKLEME LIMANI/VARIS LIMANI expecting port_id
# integers already in place, not the original port-name text.
#
# ROUTE-ONLY, NOT CARRIER-SPECIFIC (as of 2026-07-30): TRANSSHIPMENT_
# CONVERSION_FILE has no HAT ADI/carrier dimension -- it was built from
# history.shipments_archive's DISTINCT (load_port, discharge_port,
# transshipment_port) triples, which do not vary by carrier in the archive
# today. If two different carriers ever use two different transshipment
# hubs for the same load/discharge pair, this table cannot represent that
# yet -- the key would need to become "{load_port_id}_{discharge_port_id}_
# {carrier}" and the source data would need to be re-derived with carrier
# included. Flagged, not solved, here.
#
# DIRECT SERVICE: no special-casing needed. When a route has no true
# transshipment, the source archive already records transshipment_port ==
# discharge_port for that route (e.g. Ambarlı -> Newark -> Newark) -- this
# step reproduces that as-is; a direct-service route's TRANSSHIPMENT PORT
# value will simply equal its VARIS LIMANI value.
#
# KNOWN DATA GAP as of 2026-07-30: TRANSSHIPMENT_CONVERSION_FILE only covers
# the 67 (load_port, discharge_port) pairs with existing shipment history in
# history.shipments_archive. The 5 vendor_load_port locations and 4
# customer_discharge_port locations with zero archive history (see the
# 2026-07-28 project update) have NO entry here -- any live shipment routed
# through one of those ports will hard-fail this step until real route data
# is researched and added.
# =============================================================================

TRANSSHIPMENT_CONVERSION_FILE = "ConversionTable-OceanTransshipmentPortID.csv"
TRANSSHIPMENT_KEY_COL = "pair_key"
TRANSSHIPMENT_VAL_COL = "transshipment_port_id"
TRANSSHIPMENT_LOAD_PORT_COLUMN = "YUKLEME LIMANI"
TRANSSHIPMENT_DISCHARGE_PORT_COLUMN = "VARIS LIMANI"
TRANSSHIPMENT_TARGET_COLUMN = "TRANSSHIPMENT PORT"


# =============================================================================
# KARSI POZISYON NO (Phase 1 input) -- IN-PLACE character-position rewrite,
# ORDER-DEPENDENT, THREE independent edits to the SAME column
#
# KARSI POZISYON NO is a fixed-width 13-character code, e.g. "[ID]".
# Confirmed by direct inspection of Ocean-20260730.xlsx (2026-07-30): all
# 1,351 non-null values are exactly 13 characters, and the 4th character
# (index 3) is "N" in every single one. Three positions get rewritten;
# positions 5-10 (the middle 6 characters) are left untouched:
#
#   Position   Length   Becomes
#   --------   ------   -------
#   1-3        3        customer_id (from ALICI, already obfuscated)
#   4          1        random choice of E / W / S / N
#   5-10       6        UNCHANGED
#   11-13      3        region code -- see BUSINESS RULE below
#
# ORDER DEPENDENCY: this step MUST run after BOTH customer (ALICI must
# already hold customer_id) AND discharge_port (VARIS LIMANI must already
# hold port_id, needed to look up the region code).
#
# BUSINESS RULE -- region code is DISCHARGE-COUNTRY ONLY (2026-07-30):
# An earlier version of this rule also checked load-port country, worded
# as "TUR if load in {TR,DE,NL} OR discharge in {EG,KE,NG,NL}" (and
# similarly for CAN). That wording was checked against the actual
# 2026-07-30 file and produced conflicting matches (more than one region
# code) on 757 of 1,393 rows (54%) -- e.g. any Turkish-load shipment
# discharging to the US matched both TUR (via load) and CAN (via
# discharge) simultaneously. Two load-country-only alternatives were also
# checked and rejected: load-only makes AUS completely unreachable (no
# load port is ever in AU/CN/JP, so 195 genuinely APAC-bound rows would
# get silently mislabeled TUR/CAN). Discharge-country-only was verified
# against the same file and produces a PERFECT clean partition: all 10
# discharge countries actually in use split into exactly one region each,
# zero conflicts, zero gaps, across all 1,393 rows (699 TUR / 499 CAN /
# 195 AUS). This is not a coincidence -- see the business insight below.
#
# BUSINESS INSIGHT: Shipping-Worx is fundamentally an IMPORT-based
# company. Every load port is Turkish/German/Dutch/American, so load
# country was never carrying independent regional information -- every
# shipment's REGION is which country's import market it's landing in,
# not which country it left from. Each region office is responsible for
# the imports arriving in its own territory, not for the exports leaving
# Shipping-Worx's own ports. See ADR_013 for the full writeup of this
# insight and the region-code rule.
#
#   TUR if discharge country in {EG, KE, NG, NL}
#   CAN if discharge country in {BR, CA, US}
#   AUS if discharge country in {AU, CN, JP}
#
# KARSI_REGION_CONVERSION_FILE encodes this directly as port_id ->
# region_code (pre-computed from the country partition above) rather
# than requiring a two-hop port_id -> country_code -> region_code lookup
# at runtime.
# =============================================================================

KARSI_POZISYON_COLUMN = "KARSI POZISYON NO"
KARSI_EXPECTED_LENGTH = 13
KARSI_CUSTOMER_SOURCE_COLUMN = "ALICI"
KARSI_DISCHARGE_SOURCE_COLUMN = "VARIS LIMANI"
KARSI_DIRECTION_CHOICES = ("E", "W", "S", "N")
KARSI_REGION_CONVERSION_FILE = "ConversionTable-DischargePortRegion.csv"
KARSI_REGION_KEY_COL = "port_id"
KARSI_REGION_VAL_COL = "region_code"

# PERSISTENT, SELF-POPULATING assignment file -- NOT a static hand-curated
# conversion table like every one above. Added 2026-07-30 after Tolga
# clarified that duplicate real KARSI POZISYON NO values (multiple
# containers under one booking) must get the SAME assigned replacement,
# and that this consistency must hold ACROSS DAYS/RUNS, not just within
# one run. Confirmed empirically the same day: every duplicated real
# value in the current file already shares the same customer_id and
# discharge port, so persisting one assignment per real value is safe.
# See load_assignment_table()/save_assignment_table() in
# obfuscation_engine.py -- this is the one place that module writes a
# file, an explicit exception to its otherwise zero-I/O design.
KARSI_ASSIGNMENT_FILE = "Assignments-OceanShipmentKey.csv"


# =============================================================================
# MB/L NO (Phase 1 input) -- FULL replacement, NOT order-dependent on any
# other obfuscation step
#
# Replaces MB/L NO entirely with carrier_code (looked up via HAT ADI,
# which is never itself obfuscated by any other step) followed by 8
# random digits, e.g. "MEDU57391082". The 9 real carriers in the current
# Ocean file all map to a single canonical, active core.carrier row --
# confirmed 2026-07-30. MSCU (MSC's older, non-canonical SCAC) exists in
# core.carrier but is NOT used here; only the canonical MEDU is.
#
# RANDOMNESS IS NOT DETERMINISTIC -- the one deliberate exception in this
# whole pipeline. Every other obfuscated column derives from a lookup
# table (same input always produces the same output). MB/L NO's trailing
# 8 digits do not -- re-running Phase 1 on identical input will produce a
# DIFFERENT MB/L NO each time. This is intentional: a bill of lading
# number is meant to look like an arbitrary real-world identifier, not a
# derived key.
#
# HARD-FAIL POLICY, confirmed 2026-07-30: any HAT ADI value not found in
# CARRIER_CONVERSION_FILE stops the pipeline (same policy as every other
# step) so the conversion table can be updated with the missing carrier,
# rather than silently leaving a row's MB/L NO un-obfuscated.
# =============================================================================

CARRIER_CONVERSION_FILE = "ConversionTable-ERPCarrierName.csv"
CARRIER_KEY_COL = "erp_carrier_name"
CARRIER_VAL_COL = "carrier_code"
MBL_CARRIER_SOURCE_COLUMN = "HAT ADI"
MBL_TARGET_COLUMN = "MB/L NO"
MBL_RANDOM_DIGIT_COUNT = 8

# PERSISTENT, SELF-POPULATING assignment file -- same rationale as
# KARSI_ASSIGNMENT_FILE above: duplicate real MB/L NO values (confirmed
# 2026-07-30: always the same carrier across duplicates) must get the
# same assigned replacement, and that consistency must hold across runs.
# A booking can be firm before its MB/L NO is issued -- null MB/L NO is
# expected, not a gap, and is skipped exactly like every other null key
# in this pipeline.
MBL_ASSIGNMENT_FILE = "Assignments-MblNo.csv"


# =============================================================================
# SEFER NO (Phase 1 input) -- IN-PLACE digit randomization, NOT order-
# dependent on any other obfuscation step
#
# Replaces every DIGIT character in SEFER NO with a random digit
# (random.choice('0123456789')); every LETTER is left completely
# unchanged, regardless of position. Deferred 2026-08-07, picked up
# 2026-08-10 (previous week's project update logged this as explicitly
# not-yet-built).
#
# WHY NO LETTERS ARE EVER TOUCHED: SEFER NO's real-world format is far
# messier than KARSI POZISYON NO's fixed 13-character shape -- confirmed
# 2026-08-07 against real data, at least 9 distinct structural patterns
# exist (e.g. "618W", "MB612R", "AS610R", "0USCNW1TK"). Some formats have
# a genuine trailing direction letter ("618W" -> the W means Westbound);
# others have a letter that only COINCIDENTALLY happens to be one of
# N/S/E/W as part of an unrelated 2-letter carrier/service prefix code
# ("AS610R", "NL549R" -- the S/N there is not a direction indicator).
# There is no reliable way to tell these apart across every shape found,
# so rather than build a fragile per-shape classifier, no letter is ever
# randomized -- only digits. This was a deliberate scope reduction from
# an earlier design that also tried to randomize N/S/E/W specifically;
# abandoned once vessel name obfuscation (YUKLEME GEMISI, see below) was
# built separately, which was judged to cover most of the re-identification
# risk on its own, making SEFER NO a secondary safeguard rather than the
# primary one.
#
# NOT ORDER-DEPENDENT: reads and writes only SEFER NO itself; no other
# obfuscated column feeds into this one.
#
# CROSS-RUN CONSISTENCY REQUIRED, confirmed 2026-08-07 (unlike the digit-
# only scope, Tolga was explicit on this point): the same real SEFER NO
# must always produce the same replacement, across every run, not just
# within one. Uses the same load_assignment_table()/save_assignment_table()
# persisted-assignment pattern as KARSI_ASSIGNMENT_FILE/MBL_ASSIGNMENT_FILE
# above.
#
# DUPLICATE VALUES DO NOT ALWAYS MEAN THE SAME VOYAGE -- a real difference
# from KARSI POZISYON NO/MB-L NO, confirmed 2026-08-07: voyage numbers
# recur over time on different vessels/carriers (284 of 1,512 duplicate-
# value row groups in the checked file had a different vessel or carrier
# for the identical SEFER NO string). This step still assigns one
# consistent replacement per real string regardless, per explicit
# instruction -- accepting that this occasionally links two genuinely
# unrelated real voyages under one fake identity. This is acceptable
# because the goal is untraceability, not voyage-level distinctness.
#
# NO HARD-FAIL POSSIBLE: unlike every other obfuscation step, SEFER NO has
# no external reference table to validate against -- any non-null string
# is a valid input, so this step never raises ObfuscationValidationError.
# =============================================================================

SEFER_NO_COLUMN = "SEFER NO"
SEFER_NO_ASSIGNMENT_FILE = "Assignments-VoyageNo.csv"


# =============================================================================
# DURUM ADI / cargo status (Phase 1 input) -- SAME-COLUMN obfuscation, NOT
# order-dependent on any other obfuscation step, static hand-curated
# conversion table (like VENDOR_/CUSTOMER_/VESSEL_ above)
#
# Replaces the status text in DURUM ADI with core.cargo_status's
# status_code_id, per ConversionTable-ERPStatusCode.csv. Unlike vendor/
# customer/vessel, this is NOT a decoy-identity substitution -- there is
# nothing to anonymize about a shipment's processing stage. The point is
# purely dimensional modeling: DURUM ADI holds one of 30 real ERP-side
# status strings (erp_status_truncated), which collapse many-to-one onto
# 26 canonical English statuses (core.cargo_status), which further roll
# up onto 4 broad stages (core.cargo_stage). Replacing the text with the
# surrogate ID lets Power BI drill from stage -> status without carrying
# raw Turkish text through the fact table.
#
# SOURCE OF TRUTH: 06_Datasets/Company Data/ERP Status Codes.csv, six
# columns (erp_status_code_id, erp_status_code, erp_status_code_proper,
# erp_status_truncated, status_code_en, stage_id). Only two of those six
# are actually used anywhere: erp_status_truncated (this step's lookup
# key -- confirmed 2026-08-11 to be what literally appears in DURUM ADI)
# and, indirectly, status_code_id/stage_id via core.cargo_status/
# core.cargo_stage (built 2026-08-11, see 03_Database/Schema). The other
# four columns (erp_status_code, erp_status_code_proper, status_code_en
# itself) are deliberately never imported into the database or read by
# this pipeline -- status_code_en only mattered as the join key used ONCE
# to build core.cargo_status's rows and this conversion table together;
# after that one-time build, only erp_status_truncated and the resulting
# status_code_id matter at runtime.
#
# WHY A STATIC CURATED TABLE, NOT A PERSISTED ASSIGNMENT: same reasoning
# as VESSEL_ above -- ERP's status vocabulary is a small, bounded,
# slowly-changing set (30 known codes total), not a per-shipment
# transactional identifier. A genuinely new status code appearing would
# mean ERP itself gained a new workflow step, a rare, deliberate event
# worth a human reviewing rather than auto-generating a decoy for.
#
# CONFIRMED MISMATCH BETWEEN ERP Status Codes.csv AND REAL DATA, then
# CORRECTED (2026-08-11): the reference file's erp_status_truncated
# values originally did not reliably match real DURUM ADI values (only
# 2 of 11 real values in one sample file matched exactly). Tolga
# confirmed the reference file is current and corrected
# erp_status_truncated directly to match real production data -- this
# conversion table was rebuilt from that corrected source and re-verified
# (11/11 exact matches against the same real sample). status_code_en and
# stage_id were NOT affected by that correction, so core.cargo_status/
# core.cargo_stage needed no changes, only this CSV.
#
# PRIMARY KEYS DELIBERATELY GAPPED (2026-08-11, Tolga's instruction):
# core.cargo_status.status_code_id runs 100, 110, 120, ... 350 (not
# 1, 2, 3...) specifically to leave room to insert a new status between
# two existing ones later without renumbering anything. core.cargo_stage's
# stage_id (1-4) was NOT gapped -- it's a much smaller, more stable set
# matching DatabaseTable-CargoStages.csv exactly as given.
#
# HARD-FAIL POLICY, same as every other static-table step: any real
# DURUM ADI value with no entry in the conversion table stops the
# pipeline, so a new status can be curated deliberately -- confirmed
# explicitly with Tolga (2026-08-11) rather than assumed.
# =============================================================================

STATUS_CONVERSION_FILE = "ConversionTable-ERPStatusCode.csv"
STATUS_KEY_COL = "erp_status_truncated"
STATUS_VAL_COL = "cargo_status_id"
STATUS_OBFUSCATION_COLUMNS = [
    "DURUM ADI",
]


# =============================================================================
# STAFF (Phase 1 input) -- SAME-COLUMN obfuscation across TWO columns
# sharing ONE conversion table, NOT order-dependent on any other
# obfuscation step, static hand-curated conversion table (like
# VENDOR_/CUSTOMER_/VESSEL_/STATUS_ above)
#
# Replaces the employee name in PAZARLAMA TEMSILCISI ADI (account
# manager) and MUSTERI TEMSILCISI ADI (support manager) with a decoy
# identity's staff_id, per ConversionTable-ERPStaffName.csv. Same
# multi-column-one-table shape as VENDOR_OBFUSCATION_COLUMNS above --
# confirmed 2026-08-13 that the same real employee legitimately appears
# in BOTH columns (8 of 15 real staff do), so both columns must resolve
# against the SAME shared decoy pool, not two independent ones. See
# core.staff plus core.account_manager_view/core.support_manager_view
# (03_Database/Schema) for the role-playing-view side of this, same
# pattern as core.shipper_view/core.company_to_invoice_view/
# core.customer_view.
#
# GOAL IS FULL NAME CONCEALMENT, NOT JUST BUSINESS-RELATIONSHIP
# CONCEALMENT (clarified 2026-08-13): unlike vendor/customer/vessel,
# which exist to hide business relationships, staff obfuscation exists
# so a real employee's name is never exposed anywhere, personal or
# business context alike. Every decoy identity is a fully fictional
# person -- name, gender -- with no correlation to the real employee's
# actual attributes. Decoy gender is assigned to keep the POOL roughly
# balanced (8F/7M across the 15 real staff as of 2026-08-13), not to
# match any individual real employee's actual gender.
#
# WHY A STATIC CURATED TABLE, NOT A PERSISTED ASSIGNMENT: same reasoning
# as VESSEL_/STATUS_ above -- staff is a small, bounded, slowly-changing
# set (15 real employees as of 2026-08-13), not a per-shipment
# transactional identifier. A new hire is a rare, deliberate event worth
# a human curating a decoy for, not auto-generating one.
#
# SOURCE: ConversionTable-ERPStaffName.csv (15 real employee names, 0
# decoy collisions) built 2026-08-13 from Ocean-20260810-2026-08-11-19-03.csv
# (the most recent Phase 1 output at the time -- PAZARLAMA/MUSTERI
# TEMSILCISI ADI had not yet been obfuscated by any pipeline step, so
# still held real names). Decoy names deliberately avoid reusing any
# real employee's first/middle/last name component, checked
# programmatically, not just by eye.
#
# HARD-FAIL POLICY, same as every other static-table step: any real
# employee name with no entry in the conversion table stops the
# pipeline, so a new hire's decoy can be curated deliberately rather
# than auto-generated or silently skipped.
# =============================================================================

STAFF_CONVERSION_FILE = "ConversionTable-ERPStaffName.csv"
STAFF_KEY_COL = "erp_staff_name"
STAFF_VAL_COL = "staff_id"
STAFF_OBFUSCATION_COLUMNS = [
    "PAZARLAMA TEMSILCISI ADI",
    "MUSTERI TEMSILCISI ADI",
]


# =============================================================================
# LOAD PORT AGENT (Phase 1 input) -- SAME-COLUMN obfuscation, NOT order-
# dependent on any other obfuscation step, static hand-curated conversion
# table (like VENDOR_/CUSTOMER_/VESSEL_/STATUS_/STAFF_ above)
#
# Replaces the agency name in YURT ICI GEMI ACENTESI with its real
# carrier_code, per ConversionTable-ERPCarrierName.csv -- the SAME table
# CARRIER_ above uses for MB/L NO (keyed on HAT ADI). This is NOT a decoy
# substitution: core.carrier holds REAL company names and REAL SCAC
# codes, same as HAT ADI/MB/L NO's use of it. Carrier/agency identity has
# never been treated as confidential in this pipeline -- ADR 014's
# agency/forwarder DECOY-name effort (a genuinely different idea, giving
# agencies fictional identities like vendors/customers) was withdrawn
# 2026-08-05; this is a plain normalization step, not a revival of that
# withdrawn approach.
#
# ONE TABLE, TWO DIFFERENT SOURCE FIELDS: HAT ADI (the ocean carrier
# operating the vessel) and YURT ICI GEMI ACENTESI (the domestic Turkish
# agency/forwarder handling the shipment) are genuinely different real-
# world roles -- a carrier and its local agency are not always the same
# company (confirmed 2026-08-14: of 35 distinct real YURT ICI GEMI
# ACENTESI values checked, only 16 exact-matched an existing HAT ADI-side
# entry). They share ONE conversion table because both ultimately resolve
# to the same underlying concept -- a real company identified by a real
# carrier_code -- not because the two fields mean the same thing.
#
# THE COLUMN ITSELF IS NOT RENAMED HERE. "load_port_agent" is ADR 014's
# target OUTPUT name for this field, but per the established sequencing
# (see STAFF_/STATUS_ sections and the project's standing rule that the
# output-stage column rename is the deliberate LAST pipeline step), this
# function replaces VALUES within YURT ICI GEMI ACENTESI, leaving the
# raw Turkish column NAME untouched until that final rename step runs.
#
# ONLY YURT ICI GEMI ACENTESI IS COVERED HERE (2026-08-14) -- YURT DISI
# GEMI ACENTESI (ADR 014's discharge_port_agent) is NOT wired up yet.
# Do not assume it uses this same conversion table without confirming;
# overseas agencies may not overlap with core.carrier the same way.
#
# SOURCE: ConversionTable-ERPCarrierName.csv extended 2026-08-14 from 25
# to 44 rows specifically to cover this field -- 16 of the 35 real YURT
# ICI GEMI ACENTESI values already had an entry (added earlier for HAT
# ADI), 19 were added new. Of those 19, 13 needed genuinely new
# core.carrier rows (4 real SCAC codes found via research -- CGPN, VGLT,
# ASIP, MEWD -- and 9 invented placeholders, source='internal_
# placeholder', following the same pattern as the earlier MTSU/QSEU/CIRU
# additions), and 6 mapped to carrier_codes that already existed
# (APLL, HYSL used for both HECNY/HENCY TASIMACIL -- confirmed the same
# real company, a typo variant -- ONEY, WWLL).
#
# HARD-FAIL POLICY, same as every other static-table step: any real
# YURT ICI GEMI ACENTESI value with no entry in the conversion table
# stops the pipeline, so a new agency's carrier_code can be researched
# and added deliberately.
# =============================================================================

LOAD_PORT_AGENT_CONVERSION_FILE = "ConversionTable-ERPCarrierName.csv"
LOAD_PORT_AGENT_KEY_COL = "erp_carrier_name"
LOAD_PORT_AGENT_VAL_COL = "carrier_code"
LOAD_PORT_AGENT_OBFUSCATION_COLUMNS = [
    "YURT ICI GEMI ACENTESI",
]


# =============================================================================
# DISCHARGE PORT AGENT (Phase 1 input) -- DIRECT VALUE COPY, ORDER-DEPENDENT
# on load_port_agent. NOT a lookup at all -- no conversion table, no
# possibility of a hard-fail.
#
# Copies the ALREADY-RESOLVED YURT ICI GEMI ACENTESI value (a
# carrier_code, set by load_port_agent) directly into YURT DISI GEMI
# ACENTE, overwriting whatever raw text was there. This encodes a
# confirmed real business rule (2026-08-17), not an approximation: in
# container shipping, whichever entity handles the load port -- the
# carrier's own office, or a forwarder -- also handles the discharge
# port. A carrier's own agency network covers both ends; a forwarder
# used specifically because it offers that same end-to-end coverage.
#
# WHY NOT A CONVERSION TABLE, unlike every other agent-style field: the
# raw YURT DISI GEMI ACENTE column was checked directly against real
# data (2026-08-17, Ocean-20260810.xlsx) before deciding this. It is
# populated in only ~2% of rows (31 of 1737), and where populated, its
# real values (5 distinct, e.g. "[vendor]") NEVER
# matched the load-side agent even once -- including in confirmed
# "own agency" cases, where matching a real carrier's own name would be
# expected if the raw field reflected genuine business data. Confirmed
# directly: this raw field is sparse placeholder text, not meaningful
# real data -- Shipping-Worx's own source data does not actually carry
# a real discharge-side agent field; this step SYNTHESIZES one that
# reflects how the business actually operates, rather than trying to
# obfuscate or preserve the placeholder text that happens to be there.
#
# HARD ORDER DEPENDENCY: this step MUST run after load_port_agent --
# it copies that step's OUTPUT (a resolved carrier_code), not the raw
# YURT ICI GEMI ACENTESI text. If load_port_agent has not run yet in
# the same pipeline invocation, this step will copy unresolved real
# text instead of a carrier_code.
#
# NULLS PROPAGATE: if YURT ICI GEMI ACENTESI is null (no load-port agent
# recorded), YURT DISI GEMI ACENTE becomes null too -- not left as
# whatever raw text was originally there.
# =============================================================================

DISCHARGE_PORT_AGENT_SOURCE_COLUMN = "YURT ICI GEMI ACENTESI"
DISCHARGE_PORT_AGENT_TARGET_COLUMN = "YURT DISI GEMI ACENTE"


# =============================================================================
# OPERATIONS BRANCH CODE (Phase 1 input) -- SAME-COLUMN obfuscation, NOT
# order-dependent on any other obfuscation step, static hand-curated
# conversion table, HARD-FAIL (like every _CONVERSION_FILE-based step
# above)
#
# Replaces the raw branch code in OPERASYON SUBE KODU with its resolved
# branch_code, per ConversionTable-ERPOperationsBranchCode.csv. Feeds
# core.operations_group/core.branch (03_Database/Schema, built
# 2026-08-17) -- bi_operations_group_code is a GENERATED column there
# (operations_group_code || branch_code), not something this pipeline
# computes or writes directly.
#
# NOTE: core.operations_group.branch_code for the "N"/Forwarder Network
# row is 99, deliberately NOT reachable through this conversion table --
# none of the 5 raw OPERASYON SUBE KODU values below map to 99. That is
# expected: this table only ever resolves a per-shipment RAW branch
# code into a real physical branch/region; "Forwarder Network" as a
# distinct branch is a property of the operations_group row itself
# (OPERASYON GRUP KODU = "N"), not something OPERASYON SUBE KODU alone
# can express -- a Forwarder Network shipment's raw OPERASYON SUBE KODU
# still resolves to 90 (Turkey) through this table, same as any other
# Turkey-based group. Flagged here, not solved -- if BI needs the
# resolved branch_code to reflect 99 for Forwarder Network shipments
# specifically, that requires combining this step's output with
# OPERASYON GRUP KODU, not a change to this table.
#
# HARD-FAIL POLICY, same as every other static-table step: any real
# OPERASYON SUBE KODU value with no entry in the conversion table stops
# the pipeline.
# =============================================================================

OPERATIONS_BRANCH_CONVERSION_FILE = "ConversionTable-ERPOperationsBranchCode.csv"
OPERATIONS_BRANCH_KEY_COL = "OPERASYON SUBE KODU"
OPERATIONS_BRANCH_VAL_COL = "branch_code"
OPERATIONS_BRANCH_OBFUSCATION_COLUMNS = [
    "OPERASYON SUBE KODU",
]


# =============================================================================
# JOB TYPE CODE (Phase 1 input) -- SAME-COLUMN PARTIAL substitution, NOT
# order-dependent on any other obfuscation step, NEVER HARD-FAILS -- the
# ONE deliberate exception to every _CONVERSION_FILE-based step above
#
# Replaces IS TIPI ONLY where its value appears as a key in
# ConversionTable-ERPJobTypeCode.csv (erp_work_type_code_to_replace ->
# job_type_id); every value NOT present in that table -- including the
# vast majority of real IS TIPI values -- is left COMPLETELY UNCHANGED.
# Confirmed explicitly 2026-08-17: this is intentional partial
# substitution (currently just 570/575 -> 530, deprecated/merged job-
# type codes being consolidated into their replacement), not an
# exhaustive lookup -- treating it as hard-fail-on-unmapped like every
# other step would immediately stop the pipeline on nearly every row.
#
# Uses _apply_partial_mapping_to_columns() in obfuscation_engine.py, NOT
# _apply_mapping_to_columns() -- a distinct helper built specifically for
# this step's never-hard-fail, leave-everything-else-untouched behavior.
#
# TARGET TABLE: core.job_type (03_Database/Schema, built 2026-08-17 as
# core.work_type, RENAMED to core.job_type 2026-08-17 -- "job" is the
# standard freight-forwarding-industry term for this unit of work, e.g.
# CargoWise's "job type" dimension -- job_type_id as its own natural
# primary key, no composite key needed. This conversion table's own
# filename and column headers were renamed to match in the same pass
# (ConversionTable-ERPWorkTypeCode.csv -> ConversionTable-
# ERPJobTypeCode.csv, work_type_id -> job_type_id) -- the
# erp_work_type_code_to_replace KEY column keeps its original name,
# since it refers to ERP's own raw code, not this project's target
# table naming.
#
# TYPE NOTE: IS TIPI is cast to integer in Phase 0 (see INTEGER_COLS
# above) -- ConversionTable-ERPJobTypeCode.csv's numeric-looking values
# (570, 575, 530) are expected to be read by pandas as int64 natively,
# matching IS TIPI's dtype at this point in the pipeline, with no
# explicit cast required.
# =============================================================================

JOB_TYPE_CONVERSION_FILE = "ConversionTable-ERPJobTypeCode.csv"
JOB_TYPE_KEY_COL = "erp_work_type_code_to_replace"
JOB_TYPE_VAL_COL = "job_type_id"
JOB_TYPE_OBFUSCATION_COLUMNS = [
    "IS TIPI",
]


# =============================================================================
# MOTHER CARRIER CODE (Phase 1 input) -- SAME-COLUMN obfuscation, HARD
# ORDER DEPENDENCY -- the ONE step in this pipeline that must run AFTER
# mbl, not before or independently
#
# Replaces HAT ADI's real carrier name (e.g. "MSC", "CMA CGM LINE") with
# its real carrier_code, per CARRIER_CONVERSION_FILE (the SAME table used
# for MB/L NO and LOAD_PORT_AGENT_ above). NOT a decoy substitution --
# same reasoning as LOAD_PORT_AGENT_ above: core.carrier holds real
# company names and real SCAC codes. This is the field core.carrier and
# core.mother_carrier_view exist for in the first place -- "mother
# carrier" is the freight-forwarding term for the ocean carrier actually
# operating the vessel, as opposed to a booking/local agent.
#
# WHY THIS WAS MISSING UNTIL 2026-08-18: HAT ADI was used continuously as
# a LOOKUP KEY (by apply_mbl_obfuscation(), to derive MB/L NO's carrier
# prefix) from the very first obfuscation steps built, but nothing ever
# replaced HAT ADI's OWN value -- confirmed repeatedly in testing, where
# "HAT ADI still real carrier text" was treated as an EXPECTED, correct
# result. Caught 2026-08-18 while auditing ConversionTable-
# ERPColumnNames.csv for drift: that file's HAT ADI;mother_carrier_code
# row implies HAT ADI's FINAL value is a code, not real text -- but no
# step existed to actually produce that.
#
# THE CRITICAL ORDER DEPENDENCY THIS CREATES, unlike every other same-
# column step in this file: apply_mbl_obfuscation() READS HAT ADI
# expecting the REAL carrier name (its own lookup key into
# CARRIER_CONVERSION_FILE). If this step ran BEFORE mbl, HAT ADI would
# already hold a carrier_code (e.g. "MEDU") by the time mbl tried to look
# it up as a real name -- mbl would hard-fail on every row, since
# carrier_code values are not valid keys in CARRIER_CONVERSION_FILE's
# erp_carrier_name column. This step MUST be registered AFTER mbl in
# OBFUSCATION_STEPS, the opposite direction from most order dependencies
# in this pipeline (which require an EARLIER step's OUTPUT, not an
# EARLIER step's INPUT still being raw).
#
# COVERAGE CONFIRMED 2026-08-18: all 9 distinct real HAT ADI values in
# the most recent real production output (Ocean-20260813-2026-08-17-
# 16-31.csv) already have an entry in CARRIER_CONVERSION_FILE -- these
# are the same 9 "full carrier name" entries the table was originally
# built around (MSC, CMA CGM LINE, OOCL, TURKON LINE, ZIM LINE, HAPAG
# LLOYD, OCEAN NETWORK EXPRESS LINE, MAERSK LINE, MEDKONLINES). No new
# core.carrier rows were needed to close this gap.
#
# HARD-FAIL POLICY, same as every other static-table step: any real HAT
# ADI value with no entry in CARRIER_CONVERSION_FILE stops the pipeline.
# =============================================================================

MOTHER_CARRIER_CONVERSION_FILE = CARRIER_CONVERSION_FILE
MOTHER_CARRIER_KEY_COL = CARRIER_KEY_COL
MOTHER_CARRIER_VAL_COL = CARRIER_VAL_COL
MOTHER_CARRIER_OBFUSCATION_COLUMNS = [
    "HAT ADI",
]


# =============================================================================
# OUTPUT-STAGE COLUMN RENAME (Phase 1 input) -- the deliberate LAST
# transformation, run ONCE after every OBFUSCATION_STEPS entry has
# already run. NOT registered in OBFUSCATION_STEPS -- see
# obfuscation_engine.py's apply_output_stage_rename() and
# run_phase1_obfuscation.py for why this is called explicitly by the
# runner instead of looped over automatically.
#
# Drops every column mapped to COLUMN_RENAME_DROP_MARKER ("DROP") and
# renames every other column from its raw Turkish/source name to its
# final canonical English name, per COLUMN_RENAME_FILE
# (erp_column_name -> database_column_name). This is a wholesale
# column-NAME/SET restructuring, fundamentally different from every
# other step in this file, which only ever replace VALUES within
# columns that already exist (transshipment's one new column aside).
# Every _CODE/_AGENT/_ID-suffixed target name below was deliberately
# chosen to match an already-built database view's own column name
# (e.g. load_port_agent_code matches core.load_port_agent_view.
# load_port_agent_code) -- confirmed via a full drift audit against
# ConversionTable-ERPColumnNames.csv 2026-08-18, which caught and
# corrected 6 missing _id/_code suffixes, 1 stale BI_Operation_Group_
# Code passthrough that should have been DROP (bi_operations_group_code
# is a GENERATED column in core.operations_group, not a value this
# pipeline computes), and 1 wrong raw source column name entirely
# ("YURT DISI GEMI ACENTESI" corrected to the real "YURT DISI GEMI
# ACENTE" -- see apply_discharge_port_agent_obfuscation()). That same
# audit caught HAT ADI;mother_carrier_code implying a missing
# obfuscation step entirely -- see MOTHER CARRIER CODE above.
#
# SOURCE OF TRUTH: 06_Datasets/Company Data/ConversionTable-
# ERPColumnNames.csv, mirrored into OBFUSCATION_DIR 2026-08-18 matching
# every other conversion table's dual-copy convention (the pipeline
# reads the OBFUSCATION_DIR copy; 06_Datasets/Company Data/ is the
# reference/master copy Tolga edits directly).
#
# COVERAGE CONFIRMED 2026-08-18: this file's 40 erp_column_name entries
# exactly match the 40 real columns present in a genuine Phase 0 source
# file (Ocean-20260810.xlsx), confirmed by direct inspection, not
# assumed from EXPECTED_COLUMNS above. TRANSSHIPMENT PORT (added by the
# transshipment obfuscation step, not present in the raw source) is the
# 41st and final entry.
#
# HARD-FAIL POLICY, same as every other step: apply_output_stage_rename()
# raises if the DataFrame has any column with no entry in this file
# (schema drift -- a new raw column appeared that this table doesn't
# know about) OR if this file expects a column that is not actually
# present in the DataFrame (a raw column disappeared or was renamed
# upstream). Both are treated as equally serious -- a silently dropped
# or silently unrenamed column would defeat the entire point of this
# step.
# =============================================================================

COLUMN_RENAME_FILE = "ConversionTable-ERPOceanColumnNames.csv"
COLUMN_RENAME_KEY_COL = "erp_column_name"
COLUMN_RENAME_VAL_COL = "database_column_name"
COLUMN_RENAME_DROP_MARKER = "DROP"


# =============================================================================
# DATASET IDENTIFIERS
#
# This project's actual database is PostgreSQL, managed directly via the
# .sql files under 03_Database/Schema/ — config.py has no involvement in
# that connection and never did in this project. SEA_TABLE/AIR_TABLE below
# are NOT SQL table names; they're just the dataset's logical name, reused
# as the sheet name in the Phase 0 Excel output (see run_phase0_ocean_
# consolidation.py). An earlier version of this file also defined DB_DIR
# and SQLITE_PATH, pointing at a SQLite file from a previous, unrelated
# project. That SQLite file has no role in
# Shipping-Worx and those constants have been removed (2026-07-16).
# The unrelated 02_Processing/database/ folder itself — orphaned since
# that same removal — has now also been deleted (2026-07-19).
# =============================================================================

SEA_TABLE   = "Ocean"
AIR_TABLE   = "Air"

# =============================================================================
# LOGS
#
# LOG_DIR        — folder where all log files are written.
# ERROR_LOG_FILE — single append-only error table, lives in LOG_DIR.
#
# Individual run log files are named dynamically at runtime:
#   pipeline-YYYY-MM-DD-HH-MM-to-PENDING.log       (during a run)
#   pipeline-YYYY-MM-DD-HH-MM-to-YYYY-MM-DD-HH-MM.log  (after a run)
# There is no static LOG_FILE constant because the filename is not known
# until the run completes. See pipeline_logger.py for the naming logic.
# =============================================================================

LOG_DIR        = PROCESSING_DIR / "logs"
ERROR_LOG_FILE = LOG_DIR / "pipeline-error-log.csv"

# NOTE (2026-07-19): now that ADR_008's amended ingestion model uses
# 01_Ingestion/Raw/{ocean,air}/processed/ itself as the "confirmed in the
# database" signal (see OCEAN_PROCESSED / AIR_PROCESSED above), these two
# text-log constants may be redundant — a file's presence in processed/
# already records that it was ingested. Left in place, unused, until the
# file-mover logic (Phase 1) is actually designed; flagging rather than
# deciding unilaterally. Not currently imported anywhere.
PROCESSED_OCEAN_LOG = LOG_DIR / "processed_ocean.txt"
PROCESSED_AIR_LOG   = LOG_DIR / "processed_air.txt"


# =============================================================================
# BI REFERENCE DATA
# =============================================================================

DATA_ROOT  = PROCESSING_DIR / "data"
STAFF_DIR  = DATA_ROOT / "staff"
PROFIT_DIR = DATA_ROOT / "profit"


# =============================================================================
# DOCUMENTATION
# =============================================================================

DOCS_DIR = PROCESSING_DIR / "docs"


# =============================================================================
# PIPELINE IDENTITY
# =============================================================================

# Public-facing pipeline name.
# Used as Windows Application Event Log source name and in .bat display messages.
# Must also be updated in the CONFIG section of each .bat file when changed.
PIPELINE_NAME = "ShippingWorx_Data_Pipeline"

# Internal Python logger name shared across ALL modules.
LOGGER_NAME = "ShippingWorx_Pipeline_Logger"


# =============================================================================
# SCHEMA — column definitions and type mappings
#
# REQUIRED vs OPTIONAL columns:
#
#   EXPECTED_COLUMNS  — complete set of columns the output table must have,
#                       in canonical names and canonical order.
#                       = REQUIRED_COLUMNS + OPTIONAL_COLUMNS combined.
#
#   OPTIONAL_COLUMNS  — subset of EXPECTED_COLUMNS that may be absent from
#                       source files. When absent, they are filled with null
#                       and a WARNING is logged. The pipeline does NOT stop.
#
#                       Use this for columns that were added to the source
#                       system at a known point in time, so older files that
#                       pre-date the addition are still accepted.
#
#                       Current optional columns and why:
#                         KARSI YUK NO  — not present before ~mid-May 2026
#                         ODEME SEKLI   — not present before ~mid-May 2026
#                         TASIMA SEKLI  — not present before ~mid-May 2026
#
#   INTEGER_COLS      — subset of EXPECTED_COLUMNS cast to integer.
#   DATE_COLS         — subset of EXPECTED_COLUMNS cast to date.
#   FLOAT_COLS        — subset of EXPECTED_COLUMNS cast to float.
#                       Turkish decimal handling (comma → dot) applied here.
#
#   EXPECTED_HEADER_ROW_INDEX — 0-based row index where the header normally
#                       lives. If found elsewhere a WARNING is logged and
#                       the pipeline adjusts automatically.
#
# Where used: transform_engine.py, data_aggregator.py
# =============================================================================

EXPECTED_HEADER_ROW_INDEX: int = 4

EXPECTED_COLUMNS = [
    "YUK NO",
    "POZISYON NO",
    "IS TIPI",
    "OPERASYON GRUP KODU",
    "OPERASYON SUBE KODU",
    "PAZARLAMA TEMSILCISI ADI",
    "MUSTERI TEMSILCISI ADI",
    "HAT REZERVASYON NUMARASI",
    "HAT ADI",
    "YUKLEME GEMISI",
    "SEFER NO",
    "KARSI POZISYON NO",
    "KARSI YUK NO",          # optional — see OPTIONAL_COLUMNS below
    "ACILIS_TARIHI",
    "MUHTEMEL_KALKIS_TARIHI",
    "KALKIS_TARIHI",
    "FATURA KESILEN FIRMA ADI",
    "GONDERICI",
    "MUSTERI ADI",
    "ALICI",
    "YURT ICI GEMI ACENTESI",
    "YURT DISI GEMI ACENTE",     # optional — see OPTIONAL_COLUMNS below
    "YUKLEME LIMANI",
    "VARIS LIMANI",
    "NIHAI VARIS YERI",
    "VARIS ULKESI",
    "20 KONTEYNER ADEDI",
    "40 KONTEYNER ADEDI",
    "TEU",
    "KONTEYNER TIPI",
    "DURUM ADI",
    "KONSIMENTO TIPI",
    "KONSIMENTO ADET_SURET",
    "ODEME SEKLI",           # optional — see OPTIONAL_COLUMNS below
    "TASIMA SEKLI",          # optional — see OPTIONAL_COLUMNS below
    "MB/L NO",
]

# Columns that are allowed to be absent from source files.
# When absent: filled with empty string, WARNING logged, pipeline continues.
# When present: treated identically to any required column.
# To graduate a column from optional to required (i.e. all future source
# files will have it), simply remove it from this list.
OPTIONAL_COLUMNS = [
    "KARSI YUK NO",   # not present in files before ~mid-May 2026
    "ODEME SEKLI",    # not present in files before ~mid-May 2026
    "TASIMA SEKLI",   # not present in files before ~mid-May 2026
    "YURT DISI GEMI ACENTE",   # business decided not to use this field (2026-09-04)
]

INTEGER_COLS = ["YUK NO", "POZISYON NO", "IS TIPI", "OPERASYON SUBE KODU"]
DATE_COLS    = ["ACILIS_TARIHI", "MUHTEMEL_KALKIS_TARIHI", "KALKIS_TARIHI"]
FLOAT_COLS   = ["20 KONTEYNER ADEDI", "40 KONTEYNER ADEDI", "TEU"]

# Appended to the Phase 0 flat output only — not part of EXPECTED_COLUMNS,
# because it does not come from the source files. It is added empty and
# populated during Phase 1 (obfuscation). Kept as a named constant here,
# rather than a literal string in the Phase 0 script, so the column can be
# referenced identically by both the Phase 0 writer and the future Phase 1
# obfuscation script without risk of a typo-drift between the two.
OFFICE_CODE_COLUMN = "office_code"


# =============================================================================
# BUSINESS FILTERS
# =============================================================================

# The values matched by the representative, firm and consignee-rename filters
# are business data, so they live in a private, untracked table next to the
# conversion tables instead of in this file.
# Format: semicolon-delimited, header "filter_list;match_value;replacement".
# "replacement" is used by the consignee rename only and is empty otherwise.
BUSINESS_FILTER_FILE = OBFUSCATION_DIR / "BusinessFilter-Values.csv"


def _load_business_filter(filter_list: str) -> list[tuple[str, str]]:
    """Return the (match_value, replacement) pairs of one filter list, in file order.

    Fails loudly when the file or the list is missing: an empty filter would let
    rows through that must be excluded, without any visible error.
    """
    if not BUSINESS_FILTER_FILE.is_file():
        raise FileNotFoundError(f"Business filter table not found: {BUSINESS_FILTER_FILE}")
    with BUSINESS_FILTER_FILE.open(newline="", encoding="utf-8-sig") as handle:
        pairs = [(row["match_value"], row["replacement"])
                 for row in csv.DictReader(handle, delimiter=";")
                 if row["filter_list"] == filter_list]
    if not pairs or any(not match_value for match_value, _ in pairs):
        raise ValueError(f"Filter list '{filter_list}' is empty or incomplete in {BUSINESS_FILTER_FILE}")
    return pairs

REPRESENTATIVE_EXCLUSIONS = [value for value, _ in _load_business_filter("representative_exclusion")]

FIRM_EXCLUSIONS = [value for value, _ in _load_business_filter("firm_exclusion")]

ROUTE_EXCLUSIONS = [
    "AVATAR",
    "IPTAL",
]

ALICI_RENAMES = _load_business_filter("consignee_rename")


# =============================================================================
# AIR FREIGHT SCHEMA — column definitions and type mappings
#
# This section is the air equivalent of the ocean SCHEMA section above.
#
# AIR FILE CHARACTERISTICS
#   Extension:   _MES.xlsx
#   Header row:  Row 0  (no title rows — single embedded-newline header row)
#   Blank row:   Row 1  (always empty — dropped by dropna)
#   Data starts: Row 2
#
# AIR DEDUPLICATION KEY
#   Superseded: air and ocean both deduplicate on booking year + YUK NO
#   (see AIR_DEDUP_KEY below and ADR 022). MAWB NO groups several shipments.
#
# COLUMN NOTES FROM REAL FILES
#   Headers contain embedded newlines (e.g. "SEFER\nTARIHI") which the
#   transform engine strips and collapses to a single space before aliasing.
#   POZ.NO  -> normalises to POZNO  -> alias -> POZISYON NO
#   AC.TRH. -> normalises to ACTRH  -> alias -> ACILIS_TARIHI
# =============================================================================

AIR_EXPECTED_COLUMNS = [
    "YUK NO",
    "POZISYON NO",
    "IS TIPI",
    "OPERASYON GRUP KODU",
    "OPERASYON SUBE KODU",
    "PAZARLAMA TEMSILCISI ADI",
    "MUSTERI TEMSILCISI ADI",
    "MAWB NO",
    "HAVAYOLU",
    "SEFER NO",
    "KARSI POZISYON NO",     # optional — see AIR_OPTIONAL_COLUMNS below
    "KARSI YUK NO",          # optional — see AIR_OPTIONAL_COLUMNS below
    "ACILIS_TARIHI",
    "SEFER_TARIHI",
    "VARIS_TARIHI",
    "FATURA KESILEN FIRMA ADI",
    "GONDERICI",
    "MUSTERI ADI",
    "ALICI",
    "YURT DISI ACENTE",
    "CIKIS LIMANI",
    "VARIS LIMANI",
    "DURUM ADI",
    "ODEME SEKLI",           # optional — see AIR_OPTIONAL_COLUMNS below
    "TASIMA SEKLI",          # optional — see AIR_OPTIONAL_COLUMNS below
]

# Columns allowed to be absent from air source files.
# Same graduation policy as ocean OPTIONAL_COLUMNS.
AIR_OPTIONAL_COLUMNS = [
    "KARSI YUK NO",   # may be absent in early air files
    "ODEME SEKLI",    # absent in files before ~mid-May 2026 (23-col variant)
    "TASIMA SEKLI",   # absent in files before ~mid-May 2026 (23-col variant)
    "KARSI POZISYON NO" # may be absent in some work-in-progress air cargoes
]

# Air deduplication key.
#
# NOT the Master Air Waybill number (MAWB NO) — a single MAWB legitimately
# consolidates multiple distinct shipments (House AWBs) under one master
# document, so MAWB NO is a many-to-one grouping key, not a per-row unique
# identifier. Confirmed 2026-07-17: a real MAWB NO with 3 rows in one file
# had 3 different YUK NO values (3 distinct consolidated shipments), not
# 3 duplicates of the same shipment. Using MAWB NO as the dedup key was
# silently discarding 2 of every 3 such rows.
#
# YUK NO is air's actual per-shipment unique identifier — same role it
# plays for ocean. Passed to assemble_and_finalize() by whichever runner
# handles air files.
#
# YUK NO restarts every year, so Phase 0 deduplicates on booking year + YUK NO
# (ADR 022, SHWX-00109); the year comes from ACILIS_TARIHI.
AIR_DEDUP_KEY = "YUK NO"

AIR_INTEGER_COLS = ["YUK NO", "POZISYON NO", "IS TIPI", "OPERASYON SUBE KODU"]
AIR_DATE_COLS    = ["ACILIS_TARIHI", "SEFER_TARIHI", "VARIS_TARIHI"]
AIR_FLOAT_COLS: list = []    # No float columns in current air schema


# =============================================================================
# AIR OBFUSCATION (Phase 1 input) -- mirrors the OBFUSCATION section far
# above, covering fields unique to Air or requiring an Air-specific
# conversion table. Fields that are IDENTICAL in both raw column name
# AND mechanism (vendor, customer, staff, operations_branch, job_type,
# status, sefer_no) are NOT repeated here -- their existing Ocean
# config/functions are reused directly for Air. See obfuscation_engine.
# py's AIR_OBFUSCATION_STEPS registry for the complete list of what's
# reused vs. Air-specific.
#
# ALL DESIGN DECISIONS BELOW CONFIRMED WITH TOLGA 2026-09-03, after a
# ~2-week gap since Ocean Phase 1 completion. See that day's project
# update for the full back-and-forth.
# =============================================================================

# HAVAYOLU (the airline) -- confirmed NOT obfuscated at all. Unlike HAT
# ADI/mother_carrier_code in Ocean, HAVAYOLU stays as real, unobfuscated
# text. Tolga's reasoning: there is no reason to obfuscate it at this
# point, and MAWB NO (unlike MB/L NO) carries no information derived
# from the airline name -- so there is no MBL-style order dependency to
# protect either. No apply_*_obfuscation() function exists for this
# field; it is simply never touched by any AIR_OBFUSCATION_STEPS entry.

# MAWB NO (Phase 1 input) -- FULL replacement, digit-only randomization,
# PERSISTED assignment (same cross-run consistency requirement as
# SEFER NO/KARSI POZISYON NO/MB-L NO), but NO carrier-code prefix --
# confirmed real MAWB NO values carry no information derived from
# HAVAYOLU (unlike MB/L NO's carrier-code prefix from HAT ADI), so this
# is randomize-only, closer in shape to SEFER NO than to MB/L NO. Real
# values observed are pure digit strings (e.g. "[ID]",
# "[ID]") -- every digit is randomized, any non-digit character
# (none currently observed, but handled defensively, same as SEFER NO)
# is left unchanged.
AIR_MAWB_COLUMN = "MAWB NO"
AIR_MAWB_ASSIGNMENT_FILE = "Assignments-MawbNo.csv"

# HAVAYOLU (the airline) -- confirmed 2026-09-04: MUST resolve to a
# real carrier_code, not stay as real text -- reversing the 2026-09-03
# decision above once Tolga clarified the database-modeling reason: this
# column needs to actually join against core.carrier, which requires a
# real carrier_code value, not free text. Uses the SAME conversion table
# as Ocean's MOTHER_CARRIER_* (CARRIER_CONVERSION_FILE/CARRIER_KEY_COL/
# CARRIER_VAL_COL, already defined above) -- a separate
# apply_air_carrier_obfuscation() function exists in obfuscation_engine.py
# rather than reusing apply_mother_carrier_obfuscation() directly, since
# that function's target column (HAT ADI) is hardcoded, not
# parameterized -- same reasoning as every other Air-specific function
# that mirrors an Ocean one. All 6 real HAVAYOLU values (including KURYE
# -> DHLC) already have an entry in CARRIER_CONVERSION_FILE -- no new
# research needed. Unlike Ocean's HAT ADI/MB-L NO, there is no order
# dependency to protect here: MAWB NO carries no information derived
# from the airline name (confirmed 2026-09-03), so this step can run at
# any point in AIR_OBFUSCATION_STEPS.
AIR_CARRIER_OBFUSCATION_COLUMNS = [
    "HAVAYOLU",
]

# YURT DISI ACENTE (Phase 1 input) -- REMOVED 2026-09-04. On further
# consideration, Tolga decided Air shipments don't need this field at
# all -- dropped entirely rather than obfuscated. The output-stage
# rename (ConversionTable-ERPAirColumnNames.csv) now maps YURT DISI
# ACENTE straight to DROP, same as any other field with no obfuscation
# step. AIR_YURT_DISI_ACENTE_SOURCE_COLUMN/TARGET_COLUMN and
# apply_yurt_disi_acente_obfuscation() (previously here) no longer exist.

# CIKIS LIMANI / load airport (Phase 1 input) -- cross-column
# obfuscation, ORDER-DEPENDENT on vendor, same shape as Ocean's
# LOAD_PORT_* above but keyed on a SEPARATE, airport-specific
# conversion table -- Ocean's ConversionTable-VendorLoadPort.csv only
# covers seaports. Confirmed: CIKIS LIMANI depends on the resolved
# vendor (GONDERICI), matching Ocean's own LOAD_PORT_KEY_COLUMN exactly.
# ConversionTable-VendorLoadAirport.csv built 2026-09-03: nearest airport
# to each decoy vendor's own DECOY location (not the real company's
# observed shipping pattern -- confirmed explicitly, since this is not
# the production project), preferring an airport with genuine cargo
# capacity over pure geographic proximity where the two diverge (e.g.
# Bodrum's own tourist-only airport was rejected in favor of İzmir).
AIR_LOAD_PORT_CONVERSION_FILE = "ConversionTable-VendorLoadAirport.csv"
AIR_LOAD_PORT_KEY_COL = "vendor_id"
AIR_LOAD_PORT_VAL_COL = "port_id"
AIR_LOAD_PORT_KEY_COLUMN = "GONDERICI"
AIR_LOAD_PORT_TARGET_COLUMN = "CIKIS LIMANI"

# VARIS LIMANI / discharge airport (Phase 1 input) -- mirrors AIR_LOAD_
# PORT_* above, receiving side. ORDER-DEPENDENT on customer.
# ConversionTable-CustomerDischargeAirport.csv built 2026-09-03, same
# decoy-location-based sourcing as the load-airport table above.
AIR_DISCHARGE_PORT_CONVERSION_FILE = "ConversionTable-CustomerDischargeAirport.csv"
AIR_DISCHARGE_PORT_KEY_COL = "consignee_id"
AIR_DISCHARGE_PORT_VAL_COL = "port_id"
AIR_DISCHARGE_PORT_KEY_COLUMN = "ALICI"
AIR_DISCHARGE_PORT_TARGET_COLUMN = "VARIS LIMANI"

# KARSI YUK NO / shipment key (Phase 1 input) -- confirmed to be Air's
# exact counterpart to Ocean's KARSI POZISYON NO mechanism -- SAME
# three-position-edit logic (customer_id prefix / random direction
# letter / unchanged middle / region-code suffix), but on a DIFFERENT
# raw column. Verified directly against real Air sample data before
# accepting this (an initial assumption -- that Air mirrors Ocean's
# column name literally -- was WRONG and corrected after re-checking):
# in every real row checked, KARSI POZISYON NO was empty and KARSI YUK
# NO held the actual 13-character shipment-key-pattern value.
#
# EVERYTHING ELSE about the mechanism is IDENTICAL and reused directly
# from the KARSI_* constants above (KARSI_EXPECTED_LENGTH,
# KARSI_CUSTOMER_SOURCE_COLUMN, KARSI_DISCHARGE_SOURCE_COLUMN,
# KARSI_DIRECTION_CHOICES, KARSI_REGION_CONVERSION_FILE,
# KARSI_REGION_KEY_COL, KARSI_REGION_VAL_COL) -- ConversionTable-
# DischargePortRegion.csv is ALREADY shared across both modes by
# design, extended 2026-08-20/2026-08-21/2026-09-03 specifically to
# cover Air's discharge airports and the new consignee decoy locations
# (Valparaíso, Gdańsk, Kisumu) alongside Ocean's seaports.
#
# SEPARATE assignment file from Ocean's KARSI_ASSIGNMENT_FILE -- kept
# fully isolated even though the underlying mechanism is identical, to
# avoid any cross-mode collision risk between two independently-run
# pipelines' real tracking numbers, however unlikely in practice.
AIR_KARSI_POZISYON_COLUMN = "KARSI YUK NO"
AIR_KARSI_ASSIGNMENT_FILE = "Assignments-AirShipmentKey.csv"

# Air's own output-stage column rename, mirroring COLUMN_RENAME_* above.
# ConversionTable-ERPAirColumnNames.csv built by Tolga 2026-09-03,
# reviewed and one real error caught and corrected (KARSI POZISYON NO/
# KARSI YUK NO targets were initially swapped relative to the real data
# -- see AIR_KARSI_POZISYON_COLUMN note above).
AIR_COLUMN_RENAME_FILE = "ConversionTable-ERPAirColumnNames.csv"


# =============================================================================
# SHIPMENT_ID (Phase 1 output) -- fact table primary key, SHARED between
# both modes, computed AFTER the output-stage rename
#
# See ADR 016 (07_Documentation/Architecture/) for the full design record
# -- this section implements that ADR, not a new design decision on its
# own. Summary: cargo_id/position_id reset to 1 every year, so neither is
# safe as a key alone; empirically confirmed 2026-09-08 against real
# Phase 1 output that position_id also repeats across DIFFERENT cargo_id
# values (116 of 1,931 rows in one sample), and Tolga confirmed directly
# that one cargo_id can legitimately have multiple position_ids -- this
# table's grain is per-position, not per-cargo.
#
# shipment_id = year * 10^10 + cargo_id * 10^5 + position_id
# (4-digit year, 5-digit cargo_id, 5-digit position_id -- 14 digits total)
#
# MUST RUN AFTER THE OUTPUT-STAGE RENAME, not registered in
# OBFUSCATION_STEPS/AIR_OBFUSCATION_STEPS -- same reasoning as the rename
# itself (see COLUMN_RENAME_FILE section above): this reads cargo_id/
# position_id/the year-source column by their FINAL renamed names, and
# ADDS a new column rather than replacing values in an existing one.
#
# COMPUTED IN PYTHON, NOT A DATABASE GENERATED COLUMN -- deliberate,
# see ADR 016 Section 3 for the full rationale (decouples the generation
# rule from schema DDL; a future change to the rule is a Python change
# and a re-run, not a coordinated ALTER TABLE across environments).
# Enforced via UNIQUE NOT NULL on the fact table at implementation time,
# not GENERATED.
#
# YEAR SOURCE -- REVISED 2026-09-09 (see ADR 016's revision note for the
# full reasoning): the original 2026-09-08 decision used feeder_sail_
# date/departure_date, but a further edge case (a shipment booked late
# one year, delayed into the next) showed sail/departure date is an
# event fully independent of when cargo_id/position_id are actually
# assigned -- a genuine, structural collision risk, not a rare fluke.
# ACILIS_TARIHI (booking/opening date) was verified empirically
# (2026-09-09, against real Phase 0 output) to correlate with where
# cargo_id/position_id actually reset -- see ADR 016 Section 1 for the
# full verification. ACILIS_TARIHI is retained through the output-stage
# rename as a real column, renamed to "booking_date" (previously
# dropped entirely by both COLUMN_RENAME_FILE and AIR_COLUMN_RENAME_
# FILE) -- chosen over reducing it to just a year value, since keeping
# the full date preserves information that may have other analytical
# value later, at negligible extra cost.
SHIPMENT_ID_COLUMN = "shipment_id"
SHIPMENT_ID_CARGO_ID_COLUMN = "cargo_id"
SHIPMENT_ID_POSITION_ID_COLUMN = "position_id"
SHIPMENT_ID_YEAR_SOURCE_COLUMN = "booking_date"

# HARD-FAIL POLICIES, both confirmed explicitly by Tolga 2026-09-08
# (flagged as open questions in ADR 016, resolved the same day):
#
#   1. A null year-source value hard-fails -- no fallback to another
#      date or to the run date. Unlike sail/departure date (legitimately
#      blank for a genuinely pending shipment), booking_date/
#      ACILIS_TARIHI is expected to be populated the moment a booking
#      exists, so this hard-fail is expected to be rare in practice --
#      a genuine data-quality signal, not a routine operational state.
#   2. cargo_id/position_id reaching this ceiling (6+ digits) hard-fails
#      -- built in from the start per Tolga's explicit instruction,
#      rather than left as an unguarded assumption. Real data as of
#      2026-09-08 (cargo_id up to 13,594, position_id up to 11,830 in a
#      single day; ~30,000/year historical figure) leaves substantial
#      headroom under this ceiling.
SHIPMENT_ID_ID_CEILING = 100_000  # 5-digit budget per field; >= this hard-fails

# YEAR-OVERRIDE CONVERSION TABLE (added 2026-09-09) -- resolves the one
# residual collision risk ADR 016 documents: the cargo_id/position_id
# reset appears to occur a day or two BEFORE the calendar year turns
# over (bookings dated Dec 30-31 observed already carrying next year's
# low cargo_id values), so a booking genuinely dated Dec 30-31 whose
# cargo_id has NOT yet rolled over could in rare cases collide with one
# that has. A genuine collision (different cargo_id/position_id pairs
# producing the same shipment_id) HARD-FAILS -- never auto-resolved or
# silently overwritten, since the colliding rows are, by definition,
# indistinguishable by any input the formula normally uses; an automatic
# guess risks a plausible-looking WRONG key, worse than an obvious
# error. Resolution: a human determines the correct effective year per
# affected cargo_id (same distribution-based check used to verify the
# year-source correlation in ADR 016 Section 1) and records it here --
# NOT a hand-edit of any generated shipment_id value, consistent with
# every other correction in this pipeline being a source-level fix
# followed by a re-run, never a direct database edit. Starts empty;
# checked FIRST by shipment_id generation, falling back to
# SHIPMENT_ID_YEAR_SOURCE_COLUMN's own literal year when a cargo_id has
# no override entry.
SHIPMENT_ID_YEAR_OVERRIDE_FILE = "ConversionTable-ShipmentIdYearOverride.csv"
SHIPMENT_ID_YEAR_OVERRIDE_KEY_COL = "cargo_id"
SHIPMENT_ID_YEAR_OVERRIDE_VAL_COL = "override_year"


# =============================================================================
# CONTAINER TYPE (Phase 1 input, OCEAN-ONLY) -- SAME-COLUMN obfuscation,
# COMPOSITE-KEY lookup, NOT order-dependent on any other obfuscation step
#
# KONTEYNER TIPI holds a plain business term (DRY VAN / HIGH CUBE /
# REEFER / STANDARD -- confirmed 2026-09-16 as the ONLY four real values
# in production data), not an ISO 6346 code. This step resolves it to
# its real ISO 6346 size/type code, based on which container-size
# bucket the row falls into (20ft-only vs. 40ft-or-mixed) -- e.g. a
# 20ft "DRY VAN" becomes "22G0", a 40ft "HIGH CUBE" becomes "45G0".
#
# GROUNDED IN A CURATED REFERENCE, NOT THE FULL ISO 6346 STANDARD --
# considered and rejected as over-engineering 2026-09-16: the full
# standard (checked against both a public GitHub dataset and Wikipedia's
# ISO 6346 article) spans hundreds of codes across many historical/
# legacy revisions, decomposed into three genuinely separate dimensions
# (length, height/width, type) with real engineering detail (tank
# pressure ratings, bulk discharge mechanisms) that has no counterpart
# anywhere in this project's actual data. 06_Datasets/Source Files/ISO
# Container Types and Sizes.csv is a small, curated reference (~85 rows)
# matching Wikipedia's own "most common codes" table -- this step's
# CONTAINER_TYPE_CONVERSION_FILE only needs the 6 real target codes
# actually used (22G0, 25G0, 22R1, 42G0, 45G0, 45R1), not that full
# reference.
#
# COMPOSITE LOOKUP KEY: "{size_bucket}_{container_type}", e.g.
# "20FT_DRY VAN". size_bucket is computed per-row from the raw container
# counts, NOT read from any column:
#   "20FT" -- 20 KONTEYNER ADEDI > 0 AND 40 KONTEYNER ADEDI == 0
#   "40FT" -- 40 KONTEYNER ADEDI > 0, whether alone or mixed with a
#             20ft count (a mixed 20ft+40ft booking is treated as 40FT,
#             confirmed 2026-09-16)
#
# ZERO-COUNT IMPUTATION -- REVISED 2026-09-25 (see 2026-09-24/25 session
# notes for the full derivation): a row with BOTH counts genuinely at 0
# but a real container_type is a CONFIRMED, LEGITIMATE case, not a
# data-quality gap -- the count was simply never recorded even though
# real cargo existed. Resolution changed from a flat count=1 assumption
# (2026-09-16) to a TEU-DERIVED formula (2026-09-25), since TEU was
# verified empirically to be 100% populated and to satisfy
# 20ft*1 + 40ft*2 == TEU for 99.9% of rows with already-known real
# counts -- a materially more accurate source than guessing count=1
# regardless of the shipment's actual size:
#
#   if TEU % 2 == 0: 40_ft_container = TEU / 2   (20ft stays 0)
#   else:            20_ft_container = 1, 40_ft_container = (TEU - 1) / 2
#
# PERMANENTLY MUTATES the stored 20_ft_container/40_ft_container values
# -- unlike the LCL rounding rule below, which deliberately never
# touches stored values. This imputation runs BEFORE size_bucket is
# computed, so the normal lookup logic picks up the now-imputed count
# and resolves the ISO code exactly as it would for any genuinely-
# recorded count.
#
# SCOPE DELIBERATELY NARROW, confirmed 2026-09-25: this formula is NOT
# a general TEU-to-container-count deriver -- it is proven unreliable
# outside this narrow case, since a given TEU total does not uniquely
# determine a size split once genuine mixed 20ft+40ft combinations are
# possible (confirmed against real data: e.g. a real row with
# 20ft=1, 40ft=0.5, TEU=2 would be mis-derived as 40ft=1, 20ft=0 by
# this same formula if it were applied generally). It is ONLY applied
# where BOTH counts are genuinely 0 AND container_type is populated --
# rows with real, already-recorded counts are never touched by it.
#
# ROWS THIS DOES NOT COVER (both counts 0 AND TEU also 0 -- regardless
# of whether container_type is populated) are DROPPED ENTIRELY during
# Phase 0 -- see data_aggregator.py's _apply_business_filters() Rule 5
# -- rather than reaching this step at all. REVISED 2026-09-28: Rule 5
# originally only dropped when container_type was ALSO empty, which let
# a populated-container_type + TEU=0 row fall through to this step,
# where the formula above would silently no-op (0 is even, 0/2=0),
# leaving both counts at 0 with no warning and no distinguishing signal
# from an untouched row. Rule 5 now drops on TEU==0 alone, so this step
# never receives a TEU=0 case -- every row reaching the zero-count
# imputation above is guaranteed a usable, non-zero TEU. Phase 0 is a
# full, repeatable resweep every run, so a dropped row simply reappears
# on its own once the source system populates workable data for it; no
# special re-inclusion mechanism is needed.

# FRACTIONAL COUNTS ROUND UP FOR CLASSIFICATION ONLY, confirmed
# 2026-09-16: a fractional count (e.g. 0.25) signals an LCL (Less than
# a Container Load) shipment in the source data. It rounds UP to decide
# which size bucket applies -- 0.25 counts as "present" -- but the
# STORED 20_ft_container/40_ft_container values themselves are NEVER
# modified by this rule (unlike the zero-count imputation above, which
# does modify them) -- only the classification decision uses the
# rounded value.
#
# DATA-QUALITY HARD STOP (since 2026-12-17, ADR 019; a warning only before
# that) -- ONE condition, checked in BOTH Phase 0 and Phase 1: a positive
# container count with a null container_type. Enforced by
# container_type_gate.py; the shipments in
# CONTAINER_TYPE_KNOWN_EXCEPTIONS below only warn. The SECOND condition originally defined here (a null
# container count with a non-null container_type) was REMOVED entirely
# 2026-09-16, once Tolga confirmed it is a legitimate business case with
# a defined resolution (the zero-count imputation above), not something
# worth flagging -- "don't flag if not an issue."
# See check_container_type_warnings(), duplicated in both
# run_phase00_ocean_consolidation.py and run_phase01_ocean_obfuscation.py
# (matching write_flat_excel()'s existing per-runner duplication rather
# than a new shared module, confirmed 2026-09-16) -- this is a SEPARATE
# concern from the conversion step itself, which only ever touches rows
# where a size bucket AND a container_type both exist.
#
# HARD-FAIL POLICY for the CONVERSION step itself, same as every other
# static-table step: any non-null container_type value with no entry in
# the conversion table (i.e. not one of the four known terms) stops the
# pipeline -- confirmed 2026-09-16.
#
# OCEAN-ONLY: Air has no container_type/count concept at all -- this
# section has no Air counterpart, unlike most fields above.
# =============================================================================

CONTAINER_TYPE_CONVERSION_FILE = "ConversionTable-OceanContainerType.csv"
CONTAINER_TYPE_KEY_COL = "size_and_type"
CONTAINER_TYPE_VAL_COL = "iso_container_code"
CONTAINER_20FT_COLUMN = "20 KONTEYNER ADEDI"
CONTAINER_40FT_COLUMN = "40 KONTEYNER ADEDI"
CONTAINER_TYPE_COLUMN = "KONTEYNER TIPI"
CONTAINER_TEU_COLUMN = "TEU"

# (booking year, YUK NO, POZISYON NO) of shipments exported without a
# container type that left the ERP export window before being corrected.
# Every file that contains them is wrong, so they warn instead of stopping
# the run. Do not extend without an explicit decision -- see ADR 019.
CONTAINER_TYPE_KNOWN_EXCEPTIONS = frozenset({
    (2026, 7526, 6967),
    (2026, 7527, 7173),
    (2026, 7528, 6974),
})


# =============================================================================
# DEBUG ROW ID (added 2026-09-23) -- used ONLY to enrich hard-fail error
# messages, never to obfuscate or transform anything
#
# WHY THIS EXISTS: several steps (load_port, discharge_port,
# final_destination, transshipment, and their Air equivalents) are
# CROSS-COLUMN and ORDER-DEPENDENT -- their key column (e.g. ALICI for
# discharge_port) already holds an EARLIER step's resolved output
# (customer_id), not the original raw text, by the time they run. A
# hard-fail on one of these previously reported only the unmapped
# RESOLVED value (e.g. "125") -- which is never findable by searching
# the raw source file, since that exact form never appears there.
# Confirmed as a real, live problem 2026-09-23: Tolga searched a raw
# Phase 0 file for "125" (an unmapped customer_id reported by
# discharge_port) and correctly found nothing, since 125 only ever
# existed transiently inside Phase 1's in-memory DataFrame, produced by
# the customer step from the real raw text "[customer]".
#
# FIX: every hard-fail from these steps now also names the raw YUK NO
# value(s) of the affected row(s) -- YUK NO is never touched by any
# obfuscation step (renamed only at the very end, by the output-stage
# rename, which runs after every one of these), so it is ALWAYS
# genuinely present and genuinely searchable in the raw source file,
# regardless of which column's value is actually unmapped. Same column
# name in both Ocean and Air (AIR_EXPECTED_COLUMNS also has "YUK NO").
# See _enrich_unmapped_with_row_id() in obfuscation_engine.py.
# =============================================================================

DEBUG_ROW_ID_COLUMN = "YUK NO"
