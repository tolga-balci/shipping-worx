"""
File: data_aggregator.py
Layer: 02_Processing / Deduplication Engine
Responsibility: Assembles per-file DataFrames, applies business filters,
                sorts chronologically, and deduplicates by booking year + YUK NO.

WHAT THIS FILE DOES NOT DO
----------------------------
Schema validation and column type enforcement both happen in
transform_engine.py — before any file reaches this layer.
By the time assemble_and_finalize() is called, every DataFrame in the
manifest has already passed strict schema validation and has exactly
EXPECTED_COLUMNS with the correct types.

Why, then, does this file still touch column types at all (see the
"Re-enforce column types after concat" step below)? Because pd.concat()
can widen dtypes back toward object even when every input frame already
had the correct type — a well-known pandas quirk, not a sign that
transform_engine.py's work was insufficient. This file re-applies the
SAME parsing rules transform_engine.py already used, rather than
inventing a second copy of them:
  - INTEGER_COLS / DATE_COLS: same pd.to_numeric / pd.to_datetime calls.
  - FLOAT_COLS: calls FileTransformEngine._parse_numeric_cell() directly
    — the identical function transform_engine.py uses — instead of a
    local re-implementation. One parser, two call sites. This matters in
    practice: an earlier local copy here only handled the "comma =
    decimal" case and never stripped thousands-separator dots at all,
    while transform_engine.py's original stripped dots unconditionally.
    Two different bugs were possible simply because the logic lived in
    two places and could drift. Importing the one shared function removes
    that risk entirely.

This file therefore focuses purely on:
  1. Skipping errored manifest records
  2. Tagging each row with its source file and timestamp
  3. Combining all frames into one dataset
  4. Sorting chronologically (newest file first)
  5. Deduplicating by booking year + YUK NO (ADR 022). YUK NO restarts every
     year, so the same number in two booking years is two shipments.
  6. Computing derived columns (BI_Operation_Group_Code)
  7. Applying business row-exclusion filters
"""

import re
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

import pandas as pd

from config import (
    LOGGER_NAME,
    # Ocean schema defaults — used when assemble_and_finalize() is called
    # without explicit schema parameters (i.e. by the ocean runner).
    # The air runner passes its own AIR_* equivalents as arguments instead.
    EXPECTED_COLUMNS,
    INTEGER_COLS,
    DATE_COLS,
    FLOAT_COLS,
    # Business filters apply to ALL transport modes — not mode-specific.
    REPRESENTATIVE_EXCLUSIONS,
    FIRM_EXCLUSIONS,
    ROUTE_EXCLUSIONS,
    ALICI_RENAMES,
)
from transform_engine import PipelineValidationError, FileTransformEngine

log = logging.getLogger(LOGGER_NAME)


class DataAggregatorAndDeduplicator:
    """
    Assembles per-file DataFrames from the sweep manifest,
    deduplicates, and applies business filters.
    """

    @staticmethod
    def extract_file_datetime(filename: str) -> datetime:
        """
        Parses the generation timestamp from the filename.
        Expected naming format: DDMMYYYYHHMM_<suffix>.xls(x)
        Example: 08022026_1400_df7b8.XLS → 2026-02-08 14:00
        """
        try:
            base_name = Path(filename).stem
            day    = int(base_name[0:2])
            month  = int(base_name[2:4])
            year   = int(base_name[4:8])
            hour   = int(base_name[9:11])
            minute = int(base_name[11:13])
            return datetime(year, month, day, hour, minute)
        except Exception as e:
            raise PipelineValidationError(
                f"Aggregator -> Filename '{filename}' does not match the expected "
                f"naming format DDMMYYYYHHMM_suffix.xls(x). Error: {e}"
            )

    @staticmethod
    def _apply_business_filters(df: pd.DataFrame) -> pd.DataFrame:
        """
        Applies all business-defined row exclusion rules and value normalisations.
        All filter values are defined in config.py — not here.

        Rules applied in order:
          1. Drop rows where PAZARLAMA TEMSILCISI ADI or MUSTERI TEMSILCISI ADI
             contain any entry from REPRESENTATIVE_EXCLUSIONS.
          2. Drop rows where FATURA KESILEN FIRMA ADI, GONDERICI, MUSTERI ADI,
             or ALICI contain any entry from FIRM_EXCLUSIONS.
          3. Drop rows where HAT ADI contains any entry from ROUTE_EXCLUSIONS.
          4. Rename ALICI values matching any entry in ALICI_RENAMES.

        All comparisons are case-insensitive substring matches.
        """
        initial_count = len(df)

        # Rule 1: Representative / test user exclusions
        for col in ["PAZARLAMA TEMSILCISI ADI", "MUSTERI TEMSILCISI ADI"]:
            if col not in df.columns:
                continue
            col_upper = df[col].astype(str).str.upper()
            mask_keep = ~col_upper.apply(
                lambda cell: any(excl in cell for excl in REPRESENTATIVE_EXCLUSIONS)
            )
            dropped = (~mask_keep).sum()
            if dropped:
                log.info(
                    f"BusinessFilter -> Dropped {dropped} row(s) where "
                    f"'{col}' matched: {REPRESENTATIVE_EXCLUSIONS}"
                )
            df = df[mask_keep].copy()

        # Rule 2: Internal firm / reservation name exclusions
        for col in ["FATURA KESILEN FIRMA ADI", "GONDERICI", "MUSTERI ADI", "ALICI"]:
            if col not in df.columns:
                continue
            col_upper = df[col].astype(str).str.upper()
            mask_keep = ~col_upper.apply(
                lambda cell: any(excl in cell for excl in FIRM_EXCLUSIONS)
            )
            dropped = (~mask_keep).sum()
            if dropped:
                log.info(
                    f"BusinessFilter -> Dropped {dropped} row(s) where "
                    f"'{col}' matched: {FIRM_EXCLUSIONS}"
                )
            df = df[mask_keep].copy()

        # Rule 3: Route exclusions (HAT ADI)
        if "HAT ADI" in df.columns:
            col_upper = df["HAT ADI"].astype(str).str.upper()
            mask_keep = ~col_upper.apply(
                lambda cell: any(excl in cell for excl in ROUTE_EXCLUSIONS)
            )
            dropped = (~mask_keep).sum()
            if dropped:
                log.info(
                    f"BusinessFilter -> Dropped {dropped} row(s) where "
                    f"'HAT ADI' matched: {ROUTE_EXCLUSIONS}"
                )
            df = df[mask_keep].copy()

        # Rule 4: Canonical renames in ALICI
        if "ALICI" in df.columns:
            for match_fragment, canonical in ALICI_RENAMES:
                mask = df["ALICI"].astype(str).str.upper().str.contains(
                    match_fragment.upper(), na=False
                )
                count = mask.sum()
                if count:
                    df.loc[mask, "ALICI"] = canonical
                    log.info(
                        f"BusinessFilter -> Renamed {count} row(s): "
                        f"'*{match_fragment}*' → '{canonical}' in 'ALICI'."
                    )

        # Rule 5: Container-data-incomplete exclusions -- confirmed 2026-09-25
        # (revised same day). Drops rows with no workable container SIZE data:
        # both counts 0 AND TEU 0. container_type is deliberately NOT part of
        # this condition -- a populated container_type with TEU=0 still gives
        # the Phase 1 TEU-formula nothing to derive a count from, so it is
        # dropped here rather than left as a silent no-op downstream.
        container_cols = {"20 KONTEYNER ADEDI", "40 KONTEYNER ADEDI", "TEU"}
        if container_cols.issubset(df.columns):
            twenty = pd.to_numeric(df["20 KONTEYNER ADEDI"], errors="coerce").fillna(0)
            forty = pd.to_numeric(df["40 KONTEYNER ADEDI"], errors="coerce").fillna(0)
            teu = pd.to_numeric(df["TEU"], errors="coerce").fillna(0)

            mask_drop = (twenty == 0) & (forty == 0) & (teu == 0)
            dropped = int(mask_drop.sum())
            if dropped:
                dropped_yuk_no = (
                    df.loc[mask_drop, "YUK NO"].tolist() if "YUK NO" in df.columns else []
                )
                log.info(
                    f"BusinessFilter -> Dropped {dropped} row(s) with no workable "
                    f"container size data (both counts 0, TEU 0). YUK NO: {dropped_yuk_no}. "
                    f"Expected to reappear automatically once the source system "
                    f"populates workable data for these rows."
                )
            df = df[~mask_drop].copy()
        return df

    @classmethod
    def assemble_and_finalize(
        cls,
        staged_manifest: List[Dict[str, Any]],
        expected_columns: List[str]  = None,
        integer_cols:     List[str]  = None,
        date_cols:        List[str]  = None,
        float_cols:       List[str]  = None,
        dedup_key:        str        = "YUK NO",
        booking_date_col: str        = "ACILIS_TARIHI",
    ) -> pd.DataFrame:
        """
        Assembles all valid per-file DataFrames from the sweep manifest,
        sorts chronologically, deduplicates by the mode's unique key,
        and applies business filters.

        All schema parameters default to the ocean constants from config.py
        so the ocean runner needs no changes. An air runner would pass
        AIR_* equivalents explicitly.

        Parameters
        ----------
        staged_manifest   : list of manifest dicts from FolderSweeper.
        expected_columns  : canonical column list for this mode.
                            Defaults to ocean EXPECTED_COLUMNS.
        integer_cols      : columns to cast to Int64. Defaults to ocean INTEGER_COLS.
        date_cols         : columns to cast to datetime. Defaults to ocean DATE_COLS.
        float_cols        : columns to cast to float64. Defaults to ocean FLOAT_COLS.
        dedup_key         : column name used for deduplication.
                            Ocean and air: 'YUK NO'. Together with the booking
                            year it identifies one shipment (ADR 022).
        booking_date_col  : column whose year is the booking year. Cargo numbers
                            restart every year, so two rows with the same cargo
                            number and a different booking year are different
                            shipments and both stay (SHWX-00109).

        Files with HasError=True are skipped with a warning.
        Empty DataFrames are skipped silently.

        Returns a single clean DataFrame, ready for whatever downstream
        output the calling runner writes (flat Excel, SQL insert, etc.).
        If no valid data is found, returns an empty DataFrame with
        exactly expected_columns as columns.
        """
        # Resolve defaults here (not in the signature) because mutable
        # default arguments in Python are shared across all calls — a
        # classic Python footgun. None + resolution here is the safe pattern.
        if expected_columns is None:
            expected_columns = EXPECTED_COLUMNS
        if integer_cols is None:
            integer_cols = INTEGER_COLS
        if date_cols is None:
            date_cols = DATE_COLS
        if float_cols is None:
            float_cols = FLOAT_COLS
        log.info(
            f"Aggregator -> Starting assembly of "
            f"{len(staged_manifest)} manifest record(s)."
        )
        valid_payloads: List[pd.DataFrame] = []

        for record in staged_manifest:
            fname = record["FileName"]

            if record["HasError"]:
                log.warning(
                    f"Aggregator -> Skipping '{fname}': "
                    f"HasError=True — {record['ErrorMessage']}"
                )
                continue

            df_payload = record["InvokeValue"]
            if df_payload is None or df_payload.empty:
                log.warning(f"Aggregator -> Skipping '{fname}': empty DataFrame.")
                continue

            # Tag each row with the source file and its generation timestamp.
            # Source_Manifest_Timestamp is used for chronological sorting.
            df_payload["Source_Manifest_File"]      = fname
            df_payload["Source_Manifest_Timestamp"] = cls.extract_file_datetime(fname)
            valid_payloads.append(df_payload)

        if not valid_payloads:
            log.warning("Aggregator -> No valid payloads found. Returning empty DataFrame.")
            return pd.DataFrame(columns=expected_columns)

        # Combine all per-file frames into one dataset
        combined_df = pd.concat(valid_payloads, ignore_index=True)

        # Clean the dedup key BEFORE any duplicate checks, so blank/NaN
        # values don't get miscounted as "duplicates" of each other.
        combined_df[dedup_key] = (
            combined_df[dedup_key].fillna("").astype(str).str.strip()
        )
        combined_df = combined_df[combined_df[dedup_key] != ""]

        # Booking year: the second part of a shipment's identity (ADR 022).
        # It is the same year Phase 1 uses for shipment_id (ADR 016). A row
        # with no readable booking date gets no year; Phase 1 stops on it.
        if booking_date_col not in combined_df.columns:
            raise PipelineValidationError(
                f"Aggregator -> Cannot deduplicate: the booking date column "
                f"'{booking_date_col}' is missing from the combined data."
            )
        year_col = "_booking_year"
        combined_df[year_col] = pd.to_datetime(
            combined_df[booking_date_col], errors="coerce"
        ).dt.year
        no_year = int(combined_df[year_col].isna().sum())
        if no_year:
            log.warning(
                f"Aggregator -> {no_year} row(s) have no readable "
                f"'{booking_date_col}'. They are deduplicated on {dedup_key} alone "
                f"and Phase 1 will stop on them."
            )
        identity = [year_col, dedup_key]

        # Guard the "dedup_key is a primary key" assumption the whole
        # newest-file-wins model depends on. A duplicate WITHIN one file
        # (as opposed to the same key appearing across multiple daily files,
        # which is normal and expected — that's what the dedup step below
        # is for) means sort/drop_duplicates can't tell which of the two
        # rows is actually newer — it would silently keep one and drop the
        # other with no signal anything unusual happened. Considered
        # unlikely (dedup_key is treated as a primary key per file), but if
        # it ever happens, log a WARNING instead of losing data silently.
        intra_file_dupes = combined_df[
            combined_df.duplicated(subset=["Source_Manifest_File", *identity], keep=False)
        ]
        if not intra_file_dupes.empty:
            dupe_keys = intra_file_dupes[dedup_key].unique().tolist()
            log.warning(
                f"Aggregator -> {len(intra_file_dupes)} row(s) share a "
                f"{dedup_key} and booking year with another row IN THE SAME FILE — "
                f"{dedup_key} is expected to be unique per file and year. "
                f"Affected {dedup_key} value(s): {dupe_keys}. "
                f"One row per duplicate will be dropped arbitrarily by the "
                f"dedup step below."
            )

        # Sort: newest file first, then by YUK NO ascending within each file.
        # This means drop_duplicates(keep="first") retains the newest record
        # when the same YUK NO appears in multiple files.
        combined_df = combined_df.sort_values(
            by=["Source_Manifest_Timestamp", dedup_key],
            ascending=[False, True],
        )

        # Deduplicate by booking year + YUK NO — keep the first (newest)
        # occurrence. YUK NO alone dropped the older-year record whenever a new
        # year reused a number (SHWX-00109, ADR 022).
        final_df = combined_df.drop_duplicates(subset=identity, keep="first").copy()
        final_df = final_df.drop(columns=[year_col])

        log.info(
            f"Aggregator -> Deduplication complete. "
            f"{len(final_df)} unique booking year + {dedup_key} row(s) retained."
        )

        # Computed column: concatenation of group and branch codes for BI use
        final_df["BI_Operation_Group_Code"] = (
            final_df["OPERASYON GRUP KODU"].astype(str)
            + final_df["OPERASYON SUBE KODU"].astype(str)
        )

        # Re-enforce column types after concat (pandas can widen types during concat)
        for col in integer_cols:
            if col in final_df.columns:
                final_df[col] = pd.to_numeric(final_df[col], errors="coerce").astype("Int64")

        for col in date_cols:
            if col in final_df.columns:
                final_df[col] = pd.to_datetime(final_df[col], errors="coerce")

        for col in float_cols:
            if col in final_df.columns:
                # Reuse transform_engine.py's parser rather than a local
                # copy — see the module docstring "WHAT THIS FILE DOES NOT
                # DO" section for why that matters. This correctly leaves
                # native-numeric values like "0.5" or "0.84" untouched
                # (fractional container counts) while still handling the
                # rare genuine Turkish-formatted text case ("1.234,56").
                final_df[col] = (
                    final_df[col]
                    .apply(FileTransformEngine._parse_numeric_cell)
                    .astype("float64")
                )

        # String sanitisation for all non-typed columns
        protected = set(integer_cols) | set(date_cols) | set(float_cols)
        for col in final_df.columns:
            if col not in protected and col not in {"Source_Manifest_Timestamp"}:
                final_df[col] = final_df[col].fillna("").astype(str).str.strip()
                final_df[col] = final_df[col].replace(
                    ["nan", "NaN", "None", "NaT", "<NaT>"], ""
                )

        # Apply all business row-exclusion rules and value normalisations.
        # Runs AFTER type enforcement so string columns are clean for comparison.
        final_df = cls._apply_business_filters(final_df)

        return final_df
