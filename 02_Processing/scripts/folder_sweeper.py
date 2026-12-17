"""
File: folder_sweeper.py
Layer: 02_Processing / Ingestion Gates
Responsibility: File Scanner — finds Excel files in the source folder
                and calls the transform engine on each one.

SCHEMA CHANGE BEHAVIOUR
------------------------
If transform_engine raises PipelineValidationError (schema mismatch,
data type error, unreadable file), folder_sweeper does NOT catch it.
The error propagates immediately to the calling runner, which should:
  - log it at CRITICAL level
  - stop the pipeline
  - NOT mark any file as processed

This guarantees that a schema problem in ANY file stops everything.
No partial writes, no silent bad data.
"""

import logging
from pathlib import Path
from typing import List, Dict, Any, Type

from transform_engine import FileTransformEngine, PipelineValidationError
# AirFileTransformEngine is imported by callers that need it.
# This file only imports FileTransformEngine as the default for the ocean pipeline.
from config import LOGGER_NAME

log = logging.getLogger(LOGGER_NAME)


class FolderSweeper:
    """
    Scans the source directory for Excel files and calls the
    transform engine on each one.

    Two categories of exception are handled differently:

    PipelineValidationError
        Schema or data type problem. NOT caught here — propagates
        directly to the calling runner for CRITICAL logging and
        pipeline stop. The file will be retried on the next run.

    Any other Exception
        Unexpected read error (corrupt file, locked file, OS error).
        Caught here, recorded in the manifest as HasError=True, and
        logged at ERROR level. The pipeline continues with the
        remaining files. The bad file is NOT marked as processed.
    """

    @staticmethod
    def is_hidden(path: Path) -> bool:
        """Returns True if the file is hidden (dot-file or Windows hidden attribute)."""
        if path.name.startswith("."):
            return True
        try:
            import stat
            return bool(path.stat().st_file_attributes & 2)
        except AttributeError:
            return False

    @classmethod
    def sweep_and_stage(
        cls,
        folder_path_str: str,
        engine_class: Type[FileTransformEngine] = FileTransformEngine,
    ) -> List[Dict[str, Any]]:
        """
        Iterates over the source folder, filters to valid Excel files,
        and calls engine_class.transform_file() on each one.

        Parameters
        ----------
        folder_path_str : str
            Absolute path to the source folder to scan.
        engine_class : Type[FileTransformEngine]
            The transform engine class to use. Defaults to FileTransformEngine
            (ocean). Pass AirFileTransformEngine for air files.
            Any future mode (ground, rail) passes its own subclass here.
            The class is NOT instantiated — transform_file() is a classmethod.

        Returns a manifest: a list of dicts, one per candidate file:
            FileName     — the source filename
            InvokeValue  — the transformed DataFrame (None if error)
            HasError     — True if a non-validation error occurred
            ErrorMessage — the error text if HasError is True

        PipelineValidationError is intentionally NOT caught here.
        """
        log.info(f"FolderSweeper -> Scanning: '{folder_path_str}'")
        folder_path = Path(folder_path_str)

        if not folder_path.exists() or not folder_path.is_dir():
            # This is a configuration problem, not a schema problem.
            # Raise immediately — the calling runner will log it.
            raise FileNotFoundError(
                f"FolderSweeper -> Source directory does not exist: '{folder_path_str}'. "
                f"Check the source path in config.py."
            )

        staged_manifest: List[Dict[str, Any]] = []

        for file_path in sorted(folder_path.iterdir()):
            if not file_path.is_file():
                continue
            if cls.is_hidden(file_path):
                log.debug(f"FolderSweeper -> Skipping hidden file: '{file_path.name}'")
                continue
            if file_path.suffix.lower() not in {".xls", ".xlsx"}:
                log.debug(f"FolderSweeper -> Skipping non-Excel file: '{file_path.name}'")
                continue
            if file_path.name.startswith("~"):
                log.debug(f"FolderSweeper -> Skipping Excel temp lock file: '{file_path.name}'")
                continue

            log.info(f"FolderSweeper -> Processing: '{file_path.name}'")

            file_record: Dict[str, Any] = {
                "FileName":     file_path.name,
                "InvokeValue":  None,
                "HasError":     False,
                "ErrorMessage": "",
            }

            # PipelineValidationError is NOT caught here.
            # It propagates to whichever runner called sweep_and_stage.
            try:
                parsed_df = engine_class.transform_file(file_path)
                file_record["InvokeValue"] = parsed_df

            except PipelineValidationError:
                # Re-raise without catching — schema errors must stop the pipeline.
                raise

            except Exception as unexpected_err:
                # Unexpected errors (OS errors, corrupt file, etc.) are
                # recorded in the manifest. The pipeline continues.
                file_record["HasError"] = True
                file_record["ErrorMessage"] = str(unexpected_err)
                log.error(
                    f"FolderSweeper -> Unexpected read error on '{file_path.name}': "
                    f"{unexpected_err}"
                )

            staged_manifest.append(file_record)

        log.info(
            f"FolderSweeper -> Scan complete. "
            f"{len(staged_manifest)} file(s) staged. "
            f"{sum(1 for r in staged_manifest if r['HasError'])} with unexpected errors."
        )
        return staged_manifest
