"""
File: transform_engine.py
Layer: 02_Processing / Ingestion Gates
Responsibility: Reads a single Excel source file, stitches multi-row headers,
                normalises column names, validates schema, enforces column types,
                and returns a clean DataFrame ready for aggregation.

ARCHITECTURE — BASE CLASS + SUBCLASS PATTERN
---------------------------------------------
FileTransformEngine is the base class that contains the complete algorithm.
An AirFileTransformEngine subclass (not currently present in this project's
script set — air ingestion hasn't been built yet here) would inherit the
full algorithm but override only the two alias dictionaries.

This means:
  - Zero code duplication between ocean and air pipelines.
  - Adding a new transport mode = one new subclass with two new dictionaries.
  - The engine (algorithm) is tested once; only the maps differ per mode.

Visually:

    FileTransformEngine          ← ocean algorithm + ocean alias maps
          │
          └── AirFileTransformEngine   ← same algorithm, air alias maps only

HOW THE TRANSFORM ALGORITHM WORKS — STEP BY STEP
--------------------------------------------------
Each call to transform_file(file_path) does the following:

  Step 1 — Read raw Excel
      Read the entire sheet into a DataFrame with no header parsing.
      All rows come in as plain data. Header row detection is done manually.

  Step 2 — Find the header row (_find_header_row)
      Scan rows top-to-bottom looking for a row that "looks like" a header.
      The score function (_header_like_score) counts how many cells in a row
      match known canonical column names or alias names.
      A threshold of >= 6 is required to be considered a header row.

      Why >= 6? Ocean header rows score 8–23. Data rows score 0–4.
      The gap is large enough that >= 6 is safe. This threshold was validated
      by running the full file set and confirmed after fixing a bug where a
      data row containing company names with "PAZARLAMA" or "GEMI" scored 3.

  Step 3 — Stitch multi-row headers (_build_stitched_headers)
      Ocean files have up to 4 title rows before the real header.
      Some header cells span two rows (the label is split across rows).
      This step stitches consecutive header-like rows together:
        - Cells that are empty in the main header row are filled from the row above.
        - Cells that score >= 6 as a header on their own are treated as additional
          header rows and merged together.

  Step 4 — Normalise column names (_normalize_header)
      Strip whitespace, collapse internal whitespace, upper-case, remove
      punctuation (except / and _). This turns raw cell text like
      "  Yük  No. " into "YUK NO" (Turkish ü → U via ASCII approximation
      handled separately — see _normalize_header docstring).

  Step 5 — Apply alias maps (HEADER_ALIAS_MAP, COLUMN_RENAMING_MAP)
      Map normalised names → canonical names.
      HEADER_ALIAS_MAP handles known truncations and variants seen in
      source files (e.g. "POZ NO" → "POZISYON NO").
      COLUMN_RENAMING_MAP is a fallback direct lookup after aliasing.

  Step 6 — Validate schema (PipelineValidationError on failure)
      Unexpected columns   → CRITICAL stop (schema drift in source system)
      Missing REQUIRED cols → CRITICAL stop (data integrity guaranteed)
      Missing OPTIONAL cols → WARNING + fill with empty string (graceful)

  Step 7 — Enforce column types
      INTEGER_COLS, DATE_COLS, FLOAT_COLS from config.py.
      Turkish decimal comma → dot conversion applied before float parsing.

  Step 8 — Return clean DataFrame with exactly EXPECTED_COLUMNS in order.

ADDING A NEW COLUMN ALIAS (most common change)
-----------------------------------------------
If the pipeline raises CRITICAL "Unexpected column: ['XYZ']":
  1. Find the raw header text from the log.
  2. Run it through _normalize_header to get its normalised form:
         python -c "
         from transform_engine import FileTransformEngine as E
         print(E._normalize_header('RAW HEADER TEXT'))
         "
  3. Add to HEADER_ALIAS_MAP (ocean) or AirFileTransformEngine.HEADER_ALIAS_MAP:
         "NORMALISED FORM": "CANONICAL COLUMN NAME"
  4. Re-run the pipeline.
"""

import logging
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from config import (
    LOGGER_NAME,
    EXPECTED_COLUMNS,
    OPTIONAL_COLUMNS,
    INTEGER_COLS,
    DATE_COLS,
    FLOAT_COLS,
    EXPECTED_HEADER_ROW_INDEX,
)

log = logging.getLogger(LOGGER_NAME)


# =============================================================================
# PipelineValidationError
# =============================================================================

class PipelineValidationError(Exception):
    """
    Raised when a source file fails schema validation or type enforcement.

    Carries structured attributes so the calling runner can write one
    concise, machine-parseable CSV row per issue type instead of one
    multi-line blob.

    Attributes
    ----------
    filename : str
        The source filename where the error occurred.
    unexpected_cols : list[str]
        Column names found in the file that are not in EXPECTED_COLUMNS.
        Empty list if not a column-presence error.
    missing_required_cols : list[str]
        Required column names expected but absent from the file.
        Empty list if not a column-presence error.

    Usage
    -----
    raise PipelineValidationError(
        "Human-readable message",
        filename="20052026.XLS",
        unexpected_cols=["EXTRA COL"],
        missing_required_cols=[],
    )
    """

    def __init__(
        self,
        message: str,
        filename: str = "Unknown",
        unexpected_cols: Optional[List[str]] = None,
        missing_required_cols: Optional[List[str]] = None,
    ):
        super().__init__(message)
        self.filename              = filename
        self.unexpected_cols       = unexpected_cols or []
        self.missing_required_cols = missing_required_cols or []


# =============================================================================
# FileTransformEngine — Ocean base class (also inherited by AirFileTransformEngine)
# =============================================================================

class FileTransformEngine:
    """
    Reads and validates a single Excel source file.

    Class-level attributes
    ----------------------
    HEADER_ALIAS_MAP : dict[str, str]
        normalised raw header → canonical column name.
        Handles known truncations and variants in source files.
        Override in subclasses for different transport modes.

    COLUMN_RENAMING_MAP : dict[str, str]
        normalised name → canonical name for names that are already clean
        after normalisation but use a different form than the canonical name.
        Override in subclasses for different transport modes.

    All instance methods are @classmethod or @staticmethod so the class
    can be used without instantiation (FileTransformEngine.transform_file(...)).
    The subclass pattern works because Python passes `cls` as the actual
    subclass, so cls.HEADER_ALIAS_MAP resolves to the subclass's version.
    """

    # -------------------------------------------------------------------------
    # HEADER_ALIAS_MAP — OCEAN
    # Maps normalised raw header text → canonical column name.
    # These are the variants actually seen in Deniz .xls/.xlsx source files.
    # To add a new alias: normalise the raw text with _normalize_header(),
    # then add the entry here.
    # -------------------------------------------------------------------------
    # Keys are EITHER a plain normalised string (the common case) OR a
    # (normalised_text, occurrence_number) tuple for fragments that repeat
    # verbatim within one header row but mean different canonical columns
    # by position — see the "OCCURRENCE-KEYED ENTRIES" block below.
    HEADER_ALIAS_MAP: Dict[Union[str, Tuple[str, int]], str] = {

        # Load / position number variants
        "YUK NUMARASI":                  "YUK NO",
        "YUK NO.":                       "YUK NO",
        "POZ NO":                        "POZISYON NO",
        "POZ NO.":                       "POZISYON NO",
        "POZISYON":                      "POZISYON NO",

        # Operation codes
        "OP GRUP KODU":                  "OPERASYON GRUP KODU",
        "OPERASYON GRP KODU":            "OPERASYON GRUP KODU",
        "OP SUBE KODU":                  "OPERASYON SUBE KODU",
        "OPERASYON SBE KODU":            "OPERASYON SUBE KODU",

        # Representative names (truncated in some files)
        "PAZ TEMSILCISI ADI":            "PAZARLAMA TEMSILCISI ADI",
        "PAZARLAMA TEM ADI":             "PAZARLAMA TEMSILCISI ADI",
        "PAZARLAMA TEMSILCISI":          "PAZARLAMA TEMSILCISI ADI",
        "MUS TEMSILCISI ADI":            "MUSTERI TEMSILCISI ADI",
        "MUSTERI TEM ADI":               "MUSTERI TEMSILCISI ADI",
        "MUSTERI TEMSILCISI":            "MUSTERI TEMSILCISI ADI",

        # Booking / voyage
        "HAT REZ NUMARASI":              "HAT REZERVASYON NUMARASI",
        "HAT REZERVASYON NO":            "HAT REZERVASYON NUMARASI",
        "HAT REZ NO":                    "HAT REZERVASYON NUMARASI",
        "SEFER NUMARASI":                "SEFER NO",

        # Vessel / counter position
        "YUKLEME GEMIS":                 "YUKLEME GEMISI",
        "YUKLEME GMS":                   "YUKLEME GEMISI",
        "KARSI POZ NO":                  "KARSI POZISYON NO",
        "KAR POZ NO":                    "KARSI POZISYON NO",
        "KARSI POZISYON":                "KARSI POZISYON NO",
        "KARSI YUK NUMARASI":            "KARSI YUK NO",
        "KARI YUK NUMARASI":             "KARSI YUK NO",
        # Older files (pre-May 2026) used a single combined column
        # "KARSI POZISYON NO(YÜK)" where YÜK means the load/cargo number.
        # The parentheses are stripped by _normalize_header but YUK fuses
        # directly onto NO (no space between closing paren and the word),
        # producing the normalised form "KARSI POZISYON NOYUK".
        # Later exports split this into two separate columns:
        # "KARSI POZISYON NO" and "KARSI YUK NO".
        "KARSI POZISYON NOYUK":          "KARSI YUK NO",

        # Date column variants (some files use space instead of underscore)
        "ACILIS TARIHI":                 "ACILIS_TARIHI",
        "AC TARIHI":                     "ACILIS_TARIHI",
        "AC TRH":                        "ACILIS_TARIHI",
        "MUHTEMEL KALKIS TARIHI":        "MUHTEMEL_KALKIS_TARIHI",
        "MUH KALKIS TARIHI":             "MUHTEMEL_KALKIS_TARIHI",
        "KALKIS TARIHI":                 "KALKIS_TARIHI",
        "KAL TARIHI":                    "KALKIS_TARIHI",

        # Firm / party names (truncated)
        "FATURA K":                      "FATURA KESILEN FIRMA ADI",
        "FATURA KESLEN FRMA ADI":        "FATURA KESILEN FIRMA ADI",
        "FATURA KESILEN FRMA ADI":       "FATURA KESILEN FIRMA ADI",
        "FATURA FIRMA ADI":              "FATURA KESILEN FIRMA ADI",
        "GONDEREN":                      "GONDERICI",
        "GOND":                          "GONDERICI",
        "MUS ADI":                       "MUSTERI ADI",
        "MUSTERI":                       "MUSTERI ADI",

        # Agents (truncated and variant forms)
        "YURT ICI ACENTE":               "YURT ICI GEMI ACENTESI",
        "YI GEMI ACENTESI":              "YURT ICI GEMI ACENTESI",
        "YI ACENTE":                     "YURT ICI GEMI ACENTESI",
        "YURT DISI ACENTE":              "YURT DISI GEMI ACENTE",
        "YD GEMI ACENTE":                "YURT DISI GEMI ACENTE",
        "YD ACENTE":                     "YURT DISI GEMI ACENTE",
        "Y DISI ACENTE":                 "YURT DISI GEMI ACENTE",
        "Y DISI":                        "YURT DISI GEMI ACENTE",

        # Port / destination
        "YUK LIMANI":                    "YUKLEME LIMANI",
        "YUKLEME LMN":                   "YUKLEME LIMANI",
        "VARIS LMN":                     "VARIS LIMANI",
        "NIHAI VARIS":                   "NIHAI VARIS YERI",
        "NIHAI VARIS YR":                "NIHAI VARIS YERI",
        "VARIS ULK":                     "VARIS ULKESI",
        "ULKE":                          "VARIS ULKESI",

        # Container counts
        "20 KON ADEDI":                  "20 KONTEYNER ADEDI",
        "20 ADEDI":                      "20 KONTEYNER ADEDI",
        "20":                            "20 KONTEYNER ADEDI",
        "40 KON ADEDI":                  "40 KONTEYNER ADEDI",
        "40 ADEDI":                      "40 KONTEYNER ADEDI",
        "40":                            "40 KONTEYNER ADEDI",
        "KONTEYNER TIPI ADI":            "KONTEYNER TIPI",
        "KON TIPI":                      "KONTEYNER TIPI",

        # Status / consignment
        "DURUM":                         "DURUM ADI",
        "STATUS":                        "DURUM ADI",
        "KONSIMENTO TIP":                "KONSIMENTO TIPI",
        "KONS TIPI":                     "KONSIMENTO TIPI",
        "KONSIMENTO ADET":               "KONSIMENTO ADET_SURET",
        "KONS ADET SURET":               "KONSIMENTO ADET_SURET",
        "KONS ADET":                     "KONSIMENTO ADET_SURET",

        # Payment / shipping terms
        "ODE SEK":                       "ODEME SEKLI",
        "ODEME SEK":                     "ODEME SEKLI",
        "TES SEK":                       "TASIMA SEKLI",
        "TASIMA SEK":                    "TASIMA SEKLI",

        # Bill of lading
        "MBL NO":                        "MB/L NO",
        "MB L NO":                       "MB/L NO",
        "MASTER BL NO":                  "MB/L NO",
        "MASTER B L NO":                 "MB/L NO",

        # ---------------------------------------------------------------
        # Two-row split-header fragments (source template change, June 2026)
        # ---------------------------------------------------------------
        # Some ocean exports now split a column label across two physical
        # rows the same way air files do, e.g. row 3 cell "OPERASYON" +
        # row 4 cell "GRUP KODU" = "OPERASYON GRUP KODU". The existing
        # row-stitching algorithm (_build_stitched_headers) can't recover
        # these because row 3's prefix words ("OPERASYON", "PAZARLAMA",
        # "IS", "MUH.KALKIS"...) don't independently score as header-like,
        # so the gate that decides whether to stitch never fires. Rather
        # than weaken that gate (which risks corrupting columns like
        # col 32 "KONSIMENTO TIPI", whose own row-3 cell is garbled bleed
        # from a merged title cell, not a real prefix), each bottom-row
        # fragment below is aliased directly to its known canonical name.
        # These are the UNIQUE fragments — each appears at most once per
        # file, so a plain text key is safe.
        "POZNO":                         "POZISYON NO",       # raw "POZ.NO"
        "TIPI":                          "IS TIPI",            # raw "TIPI" (prefix "IS" lost)
        "GRUP KODU":                     "OPERASYON GRUP KODU",
        "SUBE KODU":                     "OPERASYON SUBE KODU",
        "NUMARASI":                      "HAT REZERVASYON NUMARASI",
        "NO":                            "SEFER NO",           # generic — only column 'NO' alone in ocean schema
        "ACTRH":                         "ACILIS_TARIHI",      # raw "AC.TRH."
        "GEMI ACENTESI":                 "YURT ICI GEMI ACENTESI",
        "ACENTE":                        "YURT DISI GEMI ACENTE",
        "VARIS YERI":                    "NIHAI VARIS YERI",
        "ADET/SURET":                    "KONSIMENTO ADET_SURET",

        # -----------------------------------------------------------
        # OCCURRENCE-KEYED ENTRIES — same dict, different key shape.
        # -----------------------------------------------------------
        # "TEMSILCISI ADI", "TARIHI", "KAD" (raw "K.Ad."), and "SEK"
        # (raw "SEK.") each appear TWICE in the same header row, meaning
        # different canonical columns depending on which occurrence it
        # is (1st = PAZARLAMA / MUHTEMEL_KALKIS / 20' / ODEME, 2nd =
        # MUSTERI / KALKIS / 40' / TASIMA). A plain text key can't
        # disambiguate two identical strings, so these keys are 2-tuples
        # (normalised_text, occurrence_number) instead of plain strings.
        #
        # WHY OCCURRENCE NUMBER, NOT COLUMN INDEX:
        # Optional columns (e.g. "Karsi Yük No") are sometimes present
        # and sometimes absent from a given export, which shifts every
        # column index after them — a (column_index, text) key would
        # work for one file and silently miss the next. The relative
        # ORDER of an ambiguous pair never changes (they're always
        # adjacent, split from the same merged title cell), so keying
        # on "1st time we see this text in the row" / "2nd time" is
        # stable regardless of which optional columns are present.
        # occurrence_number is 1-based, counted left to right, separately
        # per normalised_text. See _apply_column_name_mapping() for how
        # occurrence is counted and how these tuple keys are looked up
        # ahead of the plain-string keys above.
        ("TEMSILCISI ADI", 1):           "PAZARLAMA TEMSILCISI ADI",
        ("TEMSILCISI ADI", 2):           "MUSTERI TEMSILCISI ADI",
        ("TARIHI", 1):                   "MUHTEMEL_KALKIS_TARIHI",
        ("TARIHI", 2):                   "KALKIS_TARIHI",
        ("KAD", 1):                      "20 KONTEYNER ADEDI",   # raw "K.Ad." (1st = 20')
        ("KAD", 2):                      "40 KONTEYNER ADEDI",   # raw "K.Ad." (2nd = 40')
        ("SEK", 1):                      "ODEME SEKLI",          # raw "SEK." (1st = ODE.)
        ("SEK", 2):                      "TASIMA SEKLI",         # raw "SEK." (2nd = TES.)
    }

    # -------------------------------------------------------------------------
    # COLUMN_RENAMING_MAP — OCEAN
    # Maps normalised names that are ALREADY clean (no abbreviation, no variant)
    # directly to their canonical form.
    # This catches names that normalise to themselves but still need to be
    # confirmed as canonical (identity mapping) or have minor spacing/punctuation
    # differences that HEADER_ALIAS_MAP doesn't cover.
    # -------------------------------------------------------------------------
    COLUMN_RENAMING_MAP: Dict[str, str] = {
        "YUK NO":                        "YUK NO",
        "POZISYON NO":                   "POZISYON NO",
        "IS TIPI":                       "IS TIPI",
        "OPERASYON GRUP KODU":           "OPERASYON GRUP KODU",
        "OPERASYON SUBE KODU":           "OPERASYON SUBE KODU",
        "PAZARLAMA TEMSILCISI ADI":      "PAZARLAMA TEMSILCISI ADI",
        "MUSTERI TEMSILCISI ADI":        "MUSTERI TEMSILCISI ADI",
        "HAT REZERVASYON NUMARASI":      "HAT REZERVASYON NUMARASI",
        "HAT ADI":                       "HAT ADI",
        "YUKLEME GEMISI":                "YUKLEME GEMISI",
        "SEFER NO":                      "SEFER NO",
        "KARSI POZISYON NO":             "KARSI POZISYON NO",
        "KARSI YUK NO":                  "KARSI YUK NO",
        "ACILIS_TARIHI":                 "ACILIS_TARIHI",
        "MUHTEMEL_KALKIS_TARIHI":        "MUHTEMEL_KALKIS_TARIHI",
        "KALKIS_TARIHI":                 "KALKIS_TARIHI",
        "FATURA KESILEN FIRMA ADI":      "FATURA KESILEN FIRMA ADI",
        "GONDERICI":                     "GONDERICI",
        "MUSTERI ADI":                   "MUSTERI ADI",
        "ALICI":                         "ALICI",
        "YURT ICI GEMI ACENTESI":        "YURT ICI GEMI ACENTESI",
        "YURT DISI GEMI ACENTE":         "YURT DISI GEMI ACENTE",
        "YUKLEME LIMANI":                "YUKLEME LIMANI",
        "VARIS LIMANI":                  "VARIS LIMANI",
        "NIHAI VARIS YERI":              "NIHAI VARIS YERI",
        "VARIS ULKESI":                  "VARIS ULKESI",
        "20 KONTEYNER ADEDI":            "20 KONTEYNER ADEDI",
        "40 KONTEYNER ADEDI":            "40 KONTEYNER ADEDI",
        "TEU":                           "TEU",
        "KONTEYNER TIPI":                "KONTEYNER TIPI",
        "DURUM ADI":                     "DURUM ADI",
        "KONSIMENTO TIPI":               "KONSIMENTO TIPI",
        "KONSIMENTO ADET_SURET":         "KONSIMENTO ADET_SURET",
        "ODEME SEKLI":                   "ODEME SEKLI",
        "TASIMA SEKLI":                  "TASIMA SEKLI",
        "MB/L NO":                       "MB/L NO",
    }

    # Minimum score for a row to be treated as the header row.
    # Ocean header rows score 8-23. Data rows score 0-4.
    # Threshold of 6 leaves a safety margin on both sides.
    _HEADER_SCORE_THRESHOLD: int = 6

    # The 0-based row index where the header is EXPECTED to live.
    # Ocean default (row 4) comes from config.py.
    # AirFileTransformEngine overrides this to 0 (air files have no title rows).
    # _find_header_row reads this via cls.EXPECTED_HEADER_ROW_INDEX so the
    # subclass override is always respected.
    EXPECTED_HEADER_ROW_INDEX: int = EXPECTED_HEADER_ROW_INDEX   # ocean default from config

    # -------------------------------------------------------------------------
    # SCHEMA CLASS ATTRIBUTES — ocean defaults, overridden by subclasses
    #
    # WHY THESE ARE CLASS ATTRIBUTES AND NOT MODULE-LEVEL IMPORTS
    # ------------------------------------------------------------
    # _validate_and_reconcile_schema and _enforce_column_types need the
    # schema for whichever mode is currently running (ocean or air).
    # If they read bare module-level imports (EXPECTED_COLUMNS etc.) they
    # always get the ocean schema — the air subclass has no way to change
    # a module-level variable. Class attributes solve this: Python resolves
    # cls.EXPECTED_COLUMNS to the subclass's version at call time, exactly
    # like cls.HEADER_ALIAS_MAP already does.
    # -------------------------------------------------------------------------
    EXPECTED_COLUMNS: List[str] = EXPECTED_COLUMNS   # ocean default from config
    OPTIONAL_COLUMNS: List[str] = OPTIONAL_COLUMNS   # ocean default from config
    INTEGER_COLS:     List[str] = INTEGER_COLS        # ocean default from config
    DATE_COLS:        List[str] = DATE_COLS           # ocean default from config
    FLOAT_COLS:       List[str] = FLOAT_COLS          # ocean default from config

    # Whether DATE_COLS cells should be parsed day-first (dd/mm) or not.
    #
    # WHY THIS IS A PER-MODE CLASS ATTRIBUTE, NOT A GLOBAL CONSTANT
    # ----------------------------------------------------------------
    # Ocean and air genuinely use DIFFERENT raw date text shapes, verified
    # empirically against every file of each mode on 2026-07-02:
    #
    #   OCEAN (144,559 cells checked, 71 files): 100% arrive as unambiguous
    #   ISO text "YYYY-MM-DD HH:MM:SS" (pandas' own str(datetime) conversion
    #   of the native Excel date cell). The year leads, so day/month order
    #   is never ambiguous — dayfirst is irrelevant to correctness here,
    #   EXCEPT that passing dayfirst=True actively breaks it: pandas
    #   re-interprets the day/month pair as if it were ambiguous DD-MM
    #   text, e.g. "2026-04-12" (April 12) silently became "2026-12-04"
    #   (December 4), and "2026-04-15" became NaT (no month 15 under the
    #   swapped reading). Ocean must use dayfirst=False.
    #
    #   AIR (904 cells checked, 41 files): dates arrive as genuinely
    #   ambiguous slash-separated text "DD/MM/YYYY" (Turkish convention,
    #   day first) with NO year-first anchor to disambiguate. Here
    #   dayfirst=True is REQUIRED for correctness: "27/04/2026" only
    #   parses at all under dayfirst=True (day=27 has no valid reading
    #   as a month, so dayfirst=False produces NaT); "05/04/2026" parses
    #   to the wrong date (May 4 instead of the correct April 5) under
    #   dayfirst=False.
    #
    # Since ocean and air share the same _enforce_column_types() method
    # (inherited, not duplicated — see class docstring), a single hardcoded
    # dayfirst value cannot be correct for both. This class attribute lets
    # each subclass override it as an explicit value, exactly like
    # EXPECTED_COLUMNS / INTEGER_COLS / DATE_COLS / FLOAT_COLS above.
    DATE_DAYFIRST: bool = False   # ocean default — ISO dates, dayfirst must be False

    @classmethod
    def _get_all_known_headers(cls) -> frozenset:
        """
        Returns the complete set of normalised column names this engine recognises.
        Includes all HEADER_ALIAS_MAP keys, all COLUMN_RENAMING_MAP keys,
        and all EXPECTED_COLUMNS canonical names.

        WHY THIS IS A @classmethod AND NOT A CLASS-BODY CONSTANT
        ---------------------------------------------------------
        The obvious alternative would be a class-body frozenset:

            _ALL_KNOWN_HEADERS = frozenset(
                list(HEADER_ALIAS_MAP.keys()) + ...
            )

        That works for the ocean base class. The problem is inheritance.

        Python evaluates class-body statements ONCE, at the moment it reads
        the class definition. At that moment, HEADER_ALIAS_MAP and
        COLUMN_RENAMING_MAP refer to FileTransformEngine's ocean dictionaries.
        The frozenset is frozen with ocean keys and stored as a class attribute.

        When AirFileTransformEngine overrides HEADER_ALIAS_MAP with its air
        dictionary, the frozen set is NOT updated — it is already baked with
        ocean keys. So _header_like_score() would score air file rows against
        ocean column names. Air-only headers like 'MAWB NO', 'HAVAYOLU', and
        'CIKIS LIMANI' would never be recognised, making header detection
        unreliable for every air file.

        As a @classmethod, Python passes the ACTUAL calling class as `cls`
        at call time:

            FileTransformEngine._get_all_known_headers()
                cls = FileTransformEngine
                cls.HEADER_ALIAS_MAP = the ocean map   (correct)

            AirFileTransformEngine._get_all_known_headers()
                cls = AirFileTransformEngine
                cls.HEADER_ALIAS_MAP = the AIR map     (correct)

        The frozenset is small (under 200 entries) so computing it fresh
        per file is negligible compared to pd.read_excel() which dominates.
        """
        # HEADER_ALIAS_MAP keys are either plain strings or
        # (normalised_text, occurrence_number) tuples — see the
        # "OCCURRENCE-KEYED ENTRIES" block in HEADER_ALIAS_MAP. For
        # scoring purposes we only care about the text itself, not the
        # occurrence number, so pull key[0] out of any tuple keys.
        alias_keys_as_text = [
            key[0] if isinstance(key, tuple) else key
            for key in cls.HEADER_ALIAS_MAP.keys()
        ]
        return frozenset(
            alias_keys_as_text +
            list(cls.COLUMN_RENAMING_MAP.keys()) +
            # Canonical names appear verbatim in clean files — include them too.
            cls.EXPECTED_COLUMNS
        )

    # -------------------------------------------------------------------------
    # Public entry point
    # -------------------------------------------------------------------------

    @classmethod
    def transform_file(cls, file_path: Path) -> pd.DataFrame:
        """
        Full transform pipeline for a single Excel file.

        Parameters
        ----------
        file_path : Path
            Absolute path to the .xls or .xlsx file to process.

        Returns
        -------
        pd.DataFrame
            Clean DataFrame with exactly EXPECTED_COLUMNS as columns,
            in canonical order, with correct column types.

        Raises
        ------
        PipelineValidationError
            If the file fails schema validation or type enforcement.
            The caller (folder_sweeper.py) re-raises this without catching,
            so it propagates up to whichever runner called it and stops
            the pipeline.
        """
        fname = file_path.name
        log.info(f"TransformEngine -> Reading: '{fname}'")

        # -----------------------------------------------------------------
        # Step 1 — Read raw Excel (no header parsing — we do it manually)
        # header=None means pandas does NOT treat any row as the header.
        # All rows arrive as plain data, indexed 0, 1, 2, ...
        # -----------------------------------------------------------------
        try:
            raw_df = pd.read_excel(
                file_path,
                header=None,   # Read ALL rows as plain data
                dtype=str,     # Keep everything as text — type casting happens later
            )
        except Exception as read_err:
            raise PipelineValidationError(
                f"Could not read Excel file '{fname}': {read_err}",
                filename=fname,
            )

        if raw_df.empty:
            log.warning(f"TransformEngine -> '{fname}' is empty. Returning empty DataFrame.")
            return pd.DataFrame(columns=cls.EXPECTED_COLUMNS)

        # -----------------------------------------------------------------
        # Step 2 — Find the header row
        # _find_header_row returns the 0-based index of the row that
        # looks most like a header (highest score above threshold).
        # -----------------------------------------------------------------
        header_row_idx = cls._find_header_row(raw_df, fname)

        # -----------------------------------------------------------------
        # Step 3 — Stitch multi-row headers
        # Some header labels span two rows in the source file.
        # _build_stitched_headers merges them into a single header list.
        # -----------------------------------------------------------------
        stitched_headers = cls._build_stitched_headers(raw_df, header_row_idx, fname)

        # -----------------------------------------------------------------
        # Step 4 — Slice data rows (everything after the last header row)
        # After stitching, _build_stitched_headers tells us where data starts.
        # We rebuild the DataFrame from that point forward.
        # -----------------------------------------------------------------
        data_start_idx = cls._find_data_start(raw_df, header_row_idx)
        data_df = raw_df.iloc[data_start_idx:].copy()
        data_df.columns = stitched_headers
        data_df = data_df.reset_index(drop=True)

        # Drop rows that are entirely empty (common trailing rows in source files)
        data_df = data_df.dropna(how="all")

        log.info(
            f"TransformEngine -> '{fname}': header at row {header_row_idx}, "
            f"data from row {data_start_idx}, {len(data_df)} data rows."
        )

        # -----------------------------------------------------------------
        # Step 5 — Normalise column names and apply alias maps
        # -----------------------------------------------------------------
        data_df = cls._apply_column_name_mapping(data_df, fname)

        # -----------------------------------------------------------------
        # Step 6 — Validate schema (raises PipelineValidationError on failure)
        # -----------------------------------------------------------------
        data_df = cls._validate_and_reconcile_schema(data_df, fname)

        # -----------------------------------------------------------------
        # Step 7 — Enforce column types
        # -----------------------------------------------------------------
        data_df = cls._enforce_column_types(data_df, fname)

        # -----------------------------------------------------------------
        # Step 8 — Return columns in canonical order
        # -----------------------------------------------------------------
        data_df = data_df[cls.EXPECTED_COLUMNS]

        log.info(
            f"TransformEngine -> '{fname}': transform complete. "
            f"{len(data_df)} rows, {len(data_df.columns)} columns."
        )
        return data_df

    # -------------------------------------------------------------------------
    # Step 2 helper — Header row detection
    # -------------------------------------------------------------------------

    @classmethod
    def _header_like_score(cls, row: pd.Series) -> int:
        """
        Counts how many cells in a row match a known header name (canonical
        or alias), after normalisation.

        Higher score = more likely to be a header row.

        Scoring logic:
            For each non-null cell in the row:
              - Normalise the cell text (_normalize_header)
              - Check if the normalised text is in _ALL_KNOWN_HEADERS
              - If yes: score += 1

        Returns
        -------
        int
            Number of cells that matched a known header name.
        """
        # Build the known-header set for THIS class (ocean or air).
        # Using cls._get_all_known_headers() instead of a class-body constant
        # ensures the air subclass scores against its own air alias maps.
        # See _get_all_known_headers() docstring for the full explanation.
        known_headers = cls._get_all_known_headers()

        score = 0
        for cell in row:
            if pd.isna(cell) or str(cell).strip() == "":
                continue
            normalised = cls._normalize_header(str(cell))
            if normalised in known_headers:
                score += 1
        return score

    @classmethod
    def _find_header_row(cls, raw_df: pd.DataFrame, fname: str) -> int:
        """
        Scans rows 0 through min(15, len-1) looking for the row with the
        highest _header_like_score above the threshold.

        Logs a WARNING if the header is not at EXPECTED_HEADER_ROW_INDEX
        so that config.py can be updated to silence it.

        Parameters
        ----------
        raw_df : pd.DataFrame   The raw DataFrame (all rows as data).
        fname  : str            Source filename for log messages.

        Returns
        -------
        int   0-based index of the detected header row.

        Raises
        ------
        PipelineValidationError
            If no row in the first 15 rows scores >= threshold.
        """
        # Only scan the first 15 rows — headers are always near the top.
        # Scanning more would risk matching a data row that happens to
        # contain column-like text.
        search_limit = min(15, len(raw_df))
        best_idx   = -1
        best_score = 0

        for i in range(search_limit):
            score = cls._header_like_score(raw_df.iloc[i])
            if score > best_score:
                best_score = score
                best_idx   = i

        if best_score < cls._HEADER_SCORE_THRESHOLD:
            raise PipelineValidationError(
                f"TransformEngine -> '{fname}': could not find a header row in the "
                f"first {search_limit} rows. Best score was {best_score} "
                f"(threshold: {cls._HEADER_SCORE_THRESHOLD}). "
                f"Check the file format or update HEADER_ALIAS_MAP.",
                filename=fname,
            )

        # Use cls.EXPECTED_HEADER_ROW_INDEX, NOT the bare module-level constant.
        # The bare constant is always 4 (ocean). The air subclass overrides this
        # class attribute to 0. If we used the bare constant here, every air file
        # would log a spurious WARNING saying "header found at row 0, expected row 4".
        if best_idx != cls.EXPECTED_HEADER_ROW_INDEX:
            log.warning(
                f"TransformEngine -> '{fname}': header found at row {best_idx} "
                f"(expected row {cls.EXPECTED_HEADER_ROW_INDEX}). "
                f"Update EXPECTED_HEADER_ROW_INDEX in config.py (ocean) or the "
                f"subclass attribute (air/other modes) to silence this warning."
            )
        else:
            log.debug(
                f"TransformEngine -> '{fname}': header confirmed at row {best_idx} "
                f"(score={best_score})."
            )

        return best_idx

    # -------------------------------------------------------------------------
    # Step 3 helper — Multi-row header stitching
    # -------------------------------------------------------------------------

    @classmethod
    def _build_stitched_headers(
        cls,
        raw_df: pd.DataFrame,
        header_row_idx: int,
        fname: str,
    ) -> List[str]:
        """
        Merges the header row with any immediately preceding rows that also
        look like partial header rows.

        WHY THIS IS NEEDED
        ------------------
        Some ocean source files split a column label across two rows:

            Row 3:  [empty]   [empty]   "YUKLEME"  [empty]
            Row 4:  "YUK NO"  "POZ NO"  "GEMISI"   "SEFER NO"   ← main header

        A naive read would give "GEMISI" as a column name, which doesn't
        match any known alias. The correct column name is "YUKLEME GEMISI".

        Stitching rule:
            For each column position:
              - Start with the cell in the main header row.
              - Walk upward through the preceding row(s).
              - If the preceding row ALSO scores >= threshold (i.e. it is
                another header-like row), merge its cell with the current cell
                using a space: "YUKLEME" + " " + "GEMISI" → "YUKLEME GEMISI".
              - Stop when you reach a row that does NOT score >= threshold
                (i.e. a title row or data row — do not include those).

        The merge is additive: if both cells are non-empty, join with space.
        If only one is non-empty, use whichever is non-empty.

        Parameters
        ----------
        raw_df         : pd.DataFrame   Full raw DataFrame.
        header_row_idx : int            0-based index of the main header row.
        fname          : str            Source filename for logging.

        Returns
        -------
        List[str]   Final stitched column names, one per column.
        """
        # Start with the main header row
        main_header_row = raw_df.iloc[header_row_idx]

        # Build a list: one entry per column, initialised from the main row.
        # Replace NaN with empty string so string operations are safe.
        stitched = [
            "" if pd.isna(cell) else str(cell).strip()
            for cell in main_header_row
        ]

        # Walk upward from the row just above the main header.
        # For each row above that ALSO looks like a header row, merge its cells.
        row_above_idx = header_row_idx - 1
        while row_above_idx >= 0:
            row_above = raw_df.iloc[row_above_idx]
            score = cls._header_like_score(row_above)

            if score < cls._HEADER_SCORE_THRESHOLD:
                # This row is a title row or blank — stop stitching.
                break

            log.debug(
                f"TransformEngine -> '{fname}': stitching row {row_above_idx} "
                f"(score={score}) into header."
            )

            for col_pos, cell in enumerate(row_above):
                cell_str = "" if pd.isna(cell) else str(cell).strip()
                if not cell_str:
                    # Nothing in the row above for this column — skip.
                    continue
                if not stitched[col_pos]:
                    # Main header cell was empty — use the row-above cell.
                    stitched[col_pos] = cell_str
                else:
                    # Both are non-empty — merge: row-above + space + main.
                    stitched[col_pos] = cell_str + " " + stitched[col_pos]

            row_above_idx -= 1

        return stitched

    @classmethod
    def _find_data_start(cls, raw_df: pd.DataFrame, header_row_idx: int) -> int:
        """
        Returns the 0-based index of the first DATA row — the row immediately
        after the last header-like row.

        After the main header row there may be additional header-like rows
        (e.g. a sub-header row with units). We skip all of them.

        In practice for ocean files this is almost always header_row_idx + 1,
        but we scan forward to be safe.
        """
        idx = header_row_idx + 1
        while idx < len(raw_df):
            score = cls._header_like_score(raw_df.iloc[idx])
            if score >= cls._HEADER_SCORE_THRESHOLD:
                # This row is another header-like row — skip it.
                log.debug(
                    f"TransformEngine -> Skipping additional header-like row at index {idx} "
                    f"(score={score})."
                )
                idx += 1
            else:
                break
        return idx

    # -------------------------------------------------------------------------
    # Step 4 helper — Header normalisation
    # -------------------------------------------------------------------------

    @staticmethod
    def _normalize_header(raw: str) -> str:
        """
        Converts a raw header cell string into a normalised form for lookup.

        Normalisation steps (in order):
          1. Strip leading/trailing whitespace.
          2. Decompose Unicode characters (NFD), then encode as ASCII with
             'ignore' to drop diacritics. This converts Turkish characters:
               Ü → U,  Ö → O,  Ç → C,  Ş → S,  Ğ → G,  İ → I,  ı → i→I
             (NFD decomposition splits a character like Ü into U + combining
              diaeresis; the encode step then drops the combining mark.)
          3. Decode back to str.
          4. Upper-case.
          5. Remove punctuation EXCEPT forward-slash (/) and underscore (_).
             These two are preserved because canonical names use them:
               "MB/L NO", "KONSIMENTO ADET_SURET", "ACILIS_TARIHI"
          6. Collapse all internal whitespace runs to a single space.
          7. Strip again (removes any leading/trailing space after collapse).

        Examples
        --------
          "  Yük  No. "    → "YUK NO"
          "MB/L NO"        → "MB/L NO"
          "ACILIS_TARİHİ"  → "ACILIS_TARIHI"
          "Müşteri Adı"    → "MUSTERI ADI"
        """
        # Step 1: strip
        s = raw.strip()

        # Step 2a: explicit substitution for Turkish characters that do NOT
        # decompose via NFD because they have no combining diacritic — they are
        # their own base Unicode characters and would be silently dropped by the
        # encode("ascii","ignore") step, producing wrong output:
        #   ı (U+0131, dotless-i)   → i  (NOT dropped)
        #   İ (U+0130, dotted-I)    → I  (handled by NFD: I + combining dot above → I)
        #   ğ (U+011F, g-breve)     → g  (NOT decomposed; breve is a separate Unicode char
        #                                  but NFD gives g + U+0306 which drops to g — OK)
        # In practice only ı causes visible failures (MUSTERI ADI → MUSTERI AD).
        _TR_CHAR_MAP = str.maketrans({
            "ı": "i",   # dotless-i (U+0131) — does not decompose via NFD
            "İ": "I",   # dotted-I  (U+0130) — NFD handles this, but explicit is safer
        })
        s = s.translate(_TR_CHAR_MAP)

        # Step 2b–3: decompose remaining Unicode (Ü→U+diaeresis, Ö→O+diaeresis, etc.),
        # then encode as ASCII dropping all combining marks.
        s = unicodedata.normalize("NFD", s)
        s = s.encode("ascii", "ignore").decode("ascii")

        # Step 4: upper-case
        s = s.upper()

        # Step 5: remove punctuation except / and _
        # re.sub replaces any character that is NOT: a word character (\w),
        # a space, /, or _ with nothing.
        s = re.sub(r"[^\w\s/_]", "", s)

        # Step 6: collapse internal whitespace
        s = re.sub(r"\s+", " ", s)

        # Step 7: final strip
        s = s.strip()

        return s

    # -------------------------------------------------------------------------
    # Step 5 helper — Apply alias maps to column names
    # -------------------------------------------------------------------------

    @classmethod
    def _apply_column_name_mapping(cls, df: pd.DataFrame, fname: str) -> pd.DataFrame:
        """
        Normalises every column name and maps it through HEADER_ALIAS_MAP
        and COLUMN_RENAMING_MAP to its canonical form.

        Mapping priority (applied in order):
          1. Normalise the raw name (_normalize_header).
          2. Check HEADER_ALIAS_MAP with an occurrence-keyed tuple first:
             (normalised_text, occurrence_number). This handles fragments
             like "TEMSILCISI ADI" that appear TWICE in one header row
             but mean different canonical columns each time (1st occurrence
             = PAZARLAMA TEMSILCISI ADI, 2nd = MUSTERI TEMSILCISI ADI).
             occurrence_number is 1-based and counted left-to-right,
             separately per normalised_text.
          3. Fall back to a plain-string HEADER_ALIAS_MAP lookup for all
             unambiguous fragment aliases (the common case).
          4. If still not found, look up in COLUMN_RENAMING_MAP (handles
             names already in clean canonical form).
          5. If not found in any map, keep the normalised name as-is.
             (It will likely fail schema validation in Step 6 — intentional.)

        Logs the mapping for every column at DEBUG level so you can trace
        exactly what happened to each raw column name.

        WHY OCCURRENCE COUNTING, NOT COLUMN INDEX
        ------------------------------------------
        Optional columns (e.g. "Karsi Yük No") are present in some exports
        and absent in others. That shifts the absolute column index of every
        column that follows. Two columns sharing the same header text (e.g.
        both called "TEMSILCISI ADI") are always adjacent in every export,
        because they come from the same split merged-cell pair in the source
        template. Their ORDER relative to each other never changes, so
        "1st occurrence" / "2nd occurrence" is stable where a fixed column
        index would not be.
        """
        # Per-text occurrence counter: counts how many times each normalised
        # text has already been seen as we walk columns left to right.
        # Reset for each file (local to this call — not shared across files).
        occurrence_count: Dict[str, int] = {}

        new_columns = []
        for raw_col in df.columns:
            normalised = cls._normalize_header(str(raw_col))

            # Increment the occurrence counter for this normalised text.
            occurrence_count[normalised] = occurrence_count.get(normalised, 0) + 1
            occurrence = occurrence_count[normalised]

            # Priority 2: occurrence-keyed tuple lookup.
            # Checked BEFORE the plain-string lookup so that a text that has
            # BOTH a tuple entry ("TEMSILCISI ADI", 1) and a plain-string
            # entry "TEMSILCISI ADI" (if one were ever added by mistake) is
            # always resolved by the more-specific tuple key.
            tuple_key = (normalised, occurrence)
            if tuple_key in cls.HEADER_ALIAS_MAP:
                canonical = cls.HEADER_ALIAS_MAP[tuple_key]
                log.debug(
                    f"TransformEngine -> '{fname}': alias map (occurrence {occurrence}): "
                    f"'{raw_col}' → '{normalised}' → '{canonical}'"
                )

            # Priority 3: plain-string alias lookup (common case).
            elif normalised in cls.HEADER_ALIAS_MAP:
                canonical = cls.HEADER_ALIAS_MAP[normalised]
                log.debug(
                    f"TransformEngine -> '{fname}': alias map: "
                    f"'{raw_col}' → '{normalised}' → '{canonical}'"
                )

            # Priority 4: direct rename map (already-clean canonical text).
            elif normalised in cls.COLUMN_RENAMING_MAP:
                canonical = cls.COLUMN_RENAMING_MAP[normalised]
                log.debug(
                    f"TransformEngine -> '{fname}': rename map: "
                    f"'{raw_col}' → '{normalised}' → '{canonical}'"
                )

            else:
                # Unknown column — keep normalised name so schema validation
                # can report it by its cleaned-up name (easier to read in logs).
                canonical = normalised
                log.debug(
                    f"TransformEngine -> '{fname}': unmapped: "
                    f"'{raw_col}' → '{normalised}' (no alias found)"
                )

            new_columns.append(canonical)

        df.columns = new_columns
        return df

    # -------------------------------------------------------------------------
    # Step 6 helper — Schema validation
    # -------------------------------------------------------------------------

    @classmethod
    def _validate_and_reconcile_schema(cls, df: pd.DataFrame, fname: str) -> pd.DataFrame:
        """
        Validates that the DataFrame's columns exactly match EXPECTED_COLUMNS.

        Three outcomes:

        1. Unexpected column found (column in df not in EXPECTED_COLUMNS):
           → PipelineValidationError (CRITICAL — pipeline stops).
           Rationale: an unexpected column means the source system schema changed.
           We must not silently drop data we don't understand.

        2. Missing REQUIRED column (not in df and not in OPTIONAL_COLUMNS):
           → PipelineValidationError (CRITICAL — pipeline stops).
           Rationale: a required column being absent means data integrity is broken.

        3. Missing OPTIONAL column (not in df but listed in OPTIONAL_COLUMNS):
           → Column added with empty string values, WARNING logged.
           Rationale: optional columns are known to be absent in older files.
           The pipeline continues — the column is null for those rows.

        Parameters
        ----------
        df    : pd.DataFrame   DataFrame after column name mapping.
        fname : str            Source filename for error messages.

        Returns
        -------
        pd.DataFrame   DataFrame with exactly EXPECTED_COLUMNS as columns.
                        Optional columns have been added if missing.

        Raises
        ------
        PipelineValidationError   On unexpected or missing required columns.
        """
        actual_cols   = set(df.columns)
        expected_cols = set(cls.EXPECTED_COLUMNS)
        optional_cols = set(cls.OPTIONAL_COLUMNS)

        # --- Check 1: Unexpected columns (in file, not in schema) ---
        unexpected = actual_cols - expected_cols
        if unexpected:
            raise PipelineValidationError(
                f"TransformEngine -> '{fname}': unexpected column(s) found: "
                f"{sorted(unexpected)}. "
                f"If this column should be kept, add it to EXPECTED_COLUMNS in config.py. "
                f"If it is a renamed column, add it to HEADER_ALIAS_MAP in transform_engine.py.",
                filename=fname,
                unexpected_cols=sorted(unexpected),
            )

        # --- Check 2: Missing columns ---
        missing = expected_cols - actual_cols

        # Split missing into required vs optional
        missing_required = missing - optional_cols
        missing_optional = missing & optional_cols

        if missing_required:
            raise PipelineValidationError(
                f"TransformEngine -> '{fname}': missing REQUIRED column(s): "
                f"{sorted(missing_required)}. "
                f"If this column is sometimes absent, add it to OPTIONAL_COLUMNS in config.py.",
                filename=fname,
                missing_required_cols=sorted(missing_required),
            )

        if missing_optional:
            for col in missing_optional:
                df[col] = ""   # Fill with empty string (not NaN — keeps type consistent)
                log.warning(
                    f"TransformEngine -> '{fname}': optional column '{col}' is absent. "
                    f"Filled with empty string. (Normal for files before ~mid-May 2026.)"
                )

        log.info(
            f"TransformEngine -> '{fname}': schema validation passed. "
            f"{len(missing_optional)} optional column(s) back-filled."
        )
        return df

    # -------------------------------------------------------------------------
    # Step 7 helper — Column type enforcement
    # -------------------------------------------------------------------------

    @classmethod
    def _enforce_column_types(cls, df: pd.DataFrame, fname: str) -> pd.DataFrame:
        """
        Casts columns to their declared types from config.py.

        INTEGER_COLS — cast to pandas nullable Int64.
            Why Int64 (capital I), not int64 (lowercase)?
            pandas int64 cannot hold NaN; it raises an error if any cell is
            null. Int64 (nullable integer) holds NaN as pd.NA without error.
            Source files routinely have empty integer cells.

        DATE_COLS — cast to datetime64 via pd.to_datetime.
            pandas infers the date format automatically. If a cell cannot
            be parsed, it becomes NaT (Not a Time) instead of raising.
            We raise PipelineValidationError only if ALL values in a date
            column are NaT (indicating a fundamentally wrong column type).

        FLOAT_COLS — locale-aware numeric parsing via _parse_numeric_cell().
            A cell can arrive in one of two shapes and each needs OPPOSITE
            handling — see _parse_numeric_cell() docstring for the full
            explanation:
              1. Native Excel number (the common case) — pandas has already
                 converted it to a plain dot-decimal string via Python's own
                 str(float). Must be parsed AS-IS. This is where fractional
                 container counts live, e.g. "0.5", "0.84" (part-container /
                 LCL allocations) — genuine business data, not a formatting
                 artifact.
              2. Genuine Turkish-formatted text (rare) — dot=thousands,
                 comma=decimal, e.g. "1.234,56" → 1234.56.
            _parse_numeric_cell() is a @staticmethod (not nested in this
            method) specifically so data_aggregator.py can import and reuse
            the exact same parsing logic instead of maintaining a second,
            possibly-diverging copy.

        Parameters
        ----------
        df    : pd.DataFrame   DataFrame after schema validation.
        fname : str            Source filename for error messages.

        Returns
        -------
        pd.DataFrame   Same DataFrame with types enforced in-place.

        Raises
        ------
        PipelineValidationError
            If a column fails type enforcement in a way that indicates
            structural data corruption (e.g. 100% parse failure on a date col).
        """
        # --- INTEGER_COLS ---
        for col in cls.INTEGER_COLS:
            if col not in df.columns:
                continue
            try:
                df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
            except Exception as e:
                raise PipelineValidationError(
                    f"TransformEngine -> '{fname}': failed to cast column '{col}' "
                    f"to integer: {e}",
                    filename=fname,
                )

        # --- DATE_COLS ---
        for col in cls.DATE_COLS:
            if col not in df.columns:
                continue
            try:
                # dayfirst comes from cls.DATE_DAYFIRST (see the class attribute
                # docstring above for the full ocean-vs-air investigation). Ocean's
                # raw dates are unambiguous ISO text and REQUIRE dayfirst=False.
                # Air's raw dates are genuinely ambiguous "DD/MM/YYYY" text and
                # REQUIRE dayfirst=True. AirFileTransformEngine overrides
                # DATE_DAYFIRST = True to get this automatically via cls resolution
                # — no code duplication needed. This replaced an earlier version of
                # this fix that hardcoded dayfirst=False directly, which was correct
                # for ocean but would have silently broken air dates the same way
                # dayfirst=True previously broke ocean dates.
                parsed = pd.to_datetime(df[col], errors="coerce", dayfirst=cls.DATE_DAYFIRST)
                # If every single value is NaT the column is structurally wrong.
                all_null = parsed.isna().all()
                if all_null and df[col].notna().any():
                    raise PipelineValidationError(
                        f"TransformEngine -> '{fname}': date column '{col}' has "
                        f"non-null values but none could be parsed as dates. "
                        f"Sample values: {df[col].dropna().head(3).tolist()}",
                        filename=fname,
                    )
                df[col] = parsed
            except PipelineValidationError:
                raise
            except Exception as e:
                raise PipelineValidationError(
                    f"TransformEngine -> '{fname}': failed to parse date column "
                    f"'{col}': {e}",
                    filename=fname,
                )

        # --- FLOAT_COLS (locale-aware numeric parsing) ---
        for col in cls.FLOAT_COLS:
            if col not in df.columns:
                continue
            try:
                df[col] = df[col].apply(cls._parse_numeric_cell).astype("float64")
            except Exception as e:
                raise PipelineValidationError(
                    f"TransformEngine -> '{fname}': failed to cast float column "
                    f"'{col}': {e}",
                    filename=fname,
                )

        log.debug(f"TransformEngine -> '{fname}': column type enforcement complete.")
        return df

    # -------------------------------------------------------------------------
    # Step 7 helper — Numeric cell parsing
    #
    # This is a @staticmethod (not nested inside _enforce_column_types) for
    # one specific reason: data_aggregator.py needs to re-enforce FLOAT_COLS
    # types after pd.concat() (concatenation can widen dtypes back to
    # object). Rather than data_aggregator.py maintaining its OWN copy of
    # this parsing logic — which is exactly the "parallel dicts / scattered
    # constants" pattern this codebase avoids everywhere else — it imports
    # and calls THIS function directly. One parser, two call sites, zero
    # chance of the two copies silently drifting apart.
    # -------------------------------------------------------------------------

    @staticmethod
    def _parse_numeric_cell(val) -> float:
        """
        Parses a single FLOAT_COLS cell into a Python float.

        THE TWO SHAPES A CELL CAN ARRIVE IN
        -------------------------------------
        A cell in a FLOAT_COLS column (e.g. "40 KONTEYNER ADEDI") can reach
        this function in one of two shapes, and each shape needs OPPOSITE
        handling:

          1. NATIVE EXCEL NUMBER (the common case for these columns).
             The source system's export stores container counts as real numeric cells
             (confirmed via xlrd: ctype=2/NUMBER), including genuine
             fractions for part-container / LCL allocations, e.g. 0.5,
             0.84, 0.33 — a shipment occupying half a 40' container is
             real business data, not a typo.
             pandas reads these with dtype=str by converting the
             underlying Python float to text via str(float) — which
             ALWAYS uses a dot, on every machine, regardless of Windows
             locale. There is no "display formatting" involved at all;
             this is Python's own float-to-string conversion. A value
             here NEVER contains a comma and NEVER contains a
             thousands-grouping dot.
                 Example: 0.5  (native float)  →  "0.5"  (pandas' string)
                 Must be parsed AS-IS. Touching the dot corrupts it.

          2. TURKISH-FORMATTED TEXT (rare — only if a cell was entered or
             pasted as literal text rather than a number, carrying
             Turkish display formatting with it). This is the one case
             where "1.234,56" really does mean 1234.56 (dot=thousands,
             comma=decimal), matching tr-TR convention.
                 Example: "1.234,56"  →  1234.56

        HOW WE TELL THE TWO SHAPES APART
        -----------------------------------
        A comma is the deciding signal. Shape 1 (native number) NEVER
        contains one. Shape 2 (Turkish text) always does, because a
        Turkish-formatted decimal always uses a comma for the decimal
        part. So: comma present → treat as shape 2 and convert. No comma
        → it's already shape 1, leave the dot alone.

        THE BUG THIS REPLACED
        -----------------------
        The previous version always stripped dots first, assuming every
        cell was shape 2. That silently corrupted every shape-1
        fractional value: "0.5" → strip dot → "05" → 5.0 (10x too big).
        "0.84" → "084" → 84.0 (100x too big). Whole numbers like "3" have
        no dot to strip, so they passed through unaffected — which is
        exactly why the pivot totals were inflated by inconsistent,
        seemingly random amounts: the corruption factor depended on how
        many decimal digits happened to be in that particular row's
        value, not on any single fixed multiplier.

        Parameters
        ----------
        val : Any
            A single cell value — could already be numeric (int/float, if
            pandas inferred a numeric dtype somewhere upstream), a string,
            NaN, or None.

        Returns
        -------
        float
            The parsed value, or float("nan") if val is empty, null, or
            not parseable as a number.
        """
        if pd.isna(val):
            return float("nan")
        if isinstance(val, (int, float)):
            return float(val)

        s = str(val).strip()
        if not s or s.lower() in ("nan", "none", ""):
            return float("nan")

        if "," in s:
            # Shape 2: genuine Turkish-formatted text. Strip the thousands
            # separator (dot), then convert the decimal separator (comma)
            # to a dot for standard float parsing.
            s = s.replace(".", "").replace(",", ".")
        # else: Shape 1 (the common case for these columns). Already a
        # plain dot-decimal string — deliberately NOT touched. Stripping
        # the dot here would corrupt legitimate fractional container
        # counts like 0.5 or 0.84 into 5.0 or 84.0 (see docstring above).

        try:
            return float(s)
        except ValueError:
            return float("nan")
