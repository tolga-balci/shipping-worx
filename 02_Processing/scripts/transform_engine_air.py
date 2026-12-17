"""
File: transform_engine_air.py
Layer: 02_Processing / Ingestion Gates
Responsibility: Air (Hava) freight column alias mapping - _MES.xlsx format.

WHAT THIS FILE DOES vs transform_engine.py
-------------------------------------------
All parsing algorithm code lives in transform_engine.py (FileTransformEngine).
This file ONLY overrides the two class-level alias dictionaries.
No algorithm is duplicated.

Think of it like this:
    FileTransformEngine       = the engine (shared algorithm)
    HEADER_ALIAS_MAP (ocean)  = the ocean road map
    HEADER_ALIAS_MAP (air)    = the air road map   <- this file provides this

The engine is the same. The map tells it which roads exist.

AIR FILE CHARACTERISTICS
-------------------------------------------
  Extension:   .xlsx
  Sheet name:  Sheet  (not the Turkish-encoded sheet name used by ocean -
               irrelevant either way, since transform_file's pd.read_excel
               call doesn't specify sheet_name and defaults to the first
               sheet regardless of its name)
  Header row:  Row 0  (single row; no multi-row stitching needed)
  Blank row:   Row 1  (always empty - skipped by dropna in transform_file)
  Data starts: Row 2

NAMING CONVENTION - UNVERIFIED ASSUMPTION (flagged 2026-07-17)
-------------------------------------------
extract_file_datetime() in data_aggregator.py (shared with ocean) parses
DDMMYYYYHHMM_suffix from the filename stem. This file's docstring
originally said air files use "_MES.xlsx" as the extension - assumed here
to mean the same DDMMYYYY_HHMM_MES.xlsx pattern as ocean's
DDMMYYYY_HHMM_<hex>.XLS, just with a fixed "_MES" suffix instead of a
random one. NOT verified against real air files (the real source folder
is a symlink outside what could be read directly). If the first real run
raises PipelineValidationError from extract_file_datetime, this is the
first place to check.

TO RESOLVE "unexpected column" FOR AIR FILES
-------------------------------------------
1. Note the raw header text in the CRITICAL error message.
2. Run it through _normalize_header() to see its normalised form:
       python3 -c "
       import sys; sys.path.insert(0,'scripts')
       from transform_engine import FileTransformEngine as E
       print(E._normalize_header('YOUR RAW HEADER TEXT HERE'))
       "
3. Add to HEADER_ALIAS_MAP below:
       "NORMALISED FORM": "CANONICAL COLUMN NAME"
4. Re-run the pipeline.
"""

from transform_engine import FileTransformEngine
from typing import Dict, List
from config import (
    AIR_EXPECTED_COLUMNS,
    AIR_OPTIONAL_COLUMNS,
    AIR_INTEGER_COLS,
    AIR_DATE_COLS,
    AIR_FLOAT_COLS,
)


class AirFileTransformEngine(FileTransformEngine):
    """
    Air freight variant of the transform engine.

    Inherits ALL utility methods and the full transform_file algorithm
    from FileTransformEngine. Only the two alias dictionaries differ.

    When transform_file calls cls.HEADER_ALIAS_MAP or
    cls.COLUMN_RENAMING_MAP, Python's method resolution order (MRO)
    returns the overrides defined here instead of the ocean versions.
    """

    # Air header is always at row 0 - no title rows precede it.
    # Ocean default is row 4. Without this override every air file would log
    # a spurious WARNING: 'header found at row 0, expected row 4'.
    EXPECTED_HEADER_ROW_INDEX: int = 0

    # Air schema - replaces the ocean EXPECTED_COLUMNS / OPTIONAL_COLUMNS
    # read by _validate_and_reconcile_schema via cls.EXPECTED_COLUMNS.
    # Without this override the engine validates air files against the ocean
    # schema (36 ocean columns) and raises CRITICAL on every air column.
    EXPECTED_COLUMNS: List[str] = AIR_EXPECTED_COLUMNS
    OPTIONAL_COLUMNS: List[str] = AIR_OPTIONAL_COLUMNS

    # Air type lists - replaces the ocean INTEGER_COLS / DATE_COLS / FLOAT_COLS
    # read by _enforce_column_types via cls.INTEGER_COLS etc.
    INTEGER_COLS: List[str] = AIR_INTEGER_COLS
    DATE_COLS:    List[str] = AIR_DATE_COLS
    FLOAT_COLS:   List[str] = AIR_FLOAT_COLS

    # Air raw dates arrive as genuinely ambiguous "DD/MM/YYYY" slash-separated
    # text (Turkish convention, day first), with no year-first anchor like
    # ocean's ISO-format dates have. dayfirst=True is REQUIRED here - verified
    # against all 904 date cells across all 41 air files on 2026-07-02.
    # See the DATE_DAYFIRST docstring on FileTransformEngine (transform_engine.py)
    # for the full investigation and the ocean-side reasoning this overrides.
    DATE_DAYFIRST: bool = True

    # HEADER_ALIAS_MAP - AIR
    # Add entries here to resolve "unexpected column" CRITICAL errors
    # for air files.
    HEADER_ALIAS_MAP: Dict[str, str] = {

        # Position / load number
        "POZ NO":                   "POZISYON NO",
        "POZ NO.":                  "POZISYON NO",
        "POZNO":                    "POZISYON NO",   # raw: "POZ.NO" - dot stripped, no space

        # Airline (truncated variants seen in source files)
        "HAVAYOL":                  "HAVAYOLU",
        "HAVAYOLU FIR":             "HAVAYOLU",

        # Counter position
        "KAR POZ NO":               "KARSI POZISYON NO",
        "KARSI POZ NO":             "KARSI POZISYON NO",
        "KARI YK NUMARASI":         "KARSI YUK NO",
        "KARI YUK NUMARASI":        "KARSI YUK NO",

        # Date columns
        "AC TRH":                   "ACILIS_TARIHI",
        "ACTRH":                    "ACILIS_TARIHI",   # raw: "AC.TRH." - dots stripped, no space
        "ACILIS TARIHI":            "ACILIS_TARIHI",
        "SEFER TARIHI":             "SEFER_TARIHI",
        "SEFERTARIHI":              "SEFER_TARIHI",
        "VARIS TARIHI":             "VARIS_TARIHI",
        "VARISTARIHI":              "VARIS_TARIHI",

        # Firm / party name (truncated variants)
        "FATURA K":                 "FATURA KESILEN FIRMA ADI",
        "FATURA KESLEN FRMA ADI":   "FATURA KESILEN FIRMA ADI",
        "FATURA KESILEN FRMA ADI":  "FATURA KESILEN FIRMA ADI",

        # Foreign agent
        "Y DISI ACENTE":            "YURT DISI ACENTE",
        "Y DISI":                   "YURT DISI ACENTE",
        "YRT DISI ACENTE":          "YURT DISI ACENTE",

        # Payment / shipping terms
        "ODE SEK":                  "ODEME SEKLI",
        "ODEME SEK":                "ODEME SEKLI",
        "TES SEK":                  "TASIMA SEKLI",
        "TASIMA SEK":               "TASIMA SEKLI",
    }

    # COLUMN_RENAMING_MAP - AIR
    # Direct normalised-name -> canonical-name lookups for air columns
    # already in a clean form after _normalize_header.
    COLUMN_RENAMING_MAP: Dict[str, str] = {

        # Shared columns (same canonical name as ocean)
        "YUK NO":                    "YUK NO",
        "POZISYON NO":               "POZISYON NO",
        "IS TIPI":                   "IS TIPI",
        "OPERASYON GRUP KODU":       "OPERASYON GRUP KODU",
        "OPERASYON SUBE KODU":       "OPERASYON SUBE KODU",
        "PAZARLAMA TEMSILCISI ADI":  "PAZARLAMA TEMSILCISI ADI",
        "MUSTERI TEMSILCISI ADI":    "MUSTERI TEMSILCISI ADI",
        "SEFER NO":                  "SEFER NO",
        "KARSI POZISYON NO":         "KARSI POZISYON NO",
        "KARSI YUK NO":              "KARSI YUK NO",
        "FATURA KESILEN FIRMA ADI":  "FATURA KESILEN FIRMA ADI",
        "GONDERICI":                 "GONDERICI",
        "MUSTERI ADI":               "MUSTERI ADI",
        "ALICI":                     "ALICI",
        "VARIS LIMANI":              "VARIS LIMANI",
        "DURUM ADI":                 "DURUM ADI",
        "ODEME SEKLI":               "ODEME SEKLI",
        "TASIMA SEKLI":              "TASIMA SEKLI",

        # Air-specific columns
        "MAWB NO":                   "MAWB NO",
        "HAVAYOLU":                  "HAVAYOLU",
        "ACILIS TARIHI":             "ACILIS_TARIHI",
        "SEFER TARIHI":              "SEFER_TARIHI",
        "VARIS TARIHI":              "VARIS_TARIHI",
        "YURT DISI ACENTE":          "YURT DISI ACENTE",
        "CIKIS LIMANI":              "CIKIS LIMANI",
    }
