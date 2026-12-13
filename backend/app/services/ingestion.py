"""CSV data ingestion service for DriftLens.

Provides safe, deterministic CSV loading with explicit validation for file
existence, size/row limits, empty files, malformed CSVs, duplicate headers,
and required contract columns without mutating source files.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from pandas.errors import EmptyDataError, ParserError

from backend.app.core.exceptions import (
    DatasetNotFoundError,
    DuplicateColumnError,
    EmptyDatasetError,
    EmptyFileError,
    FileSizeLimitError,
    MalformedCSVError,
    MissingRequiredColumnsError,
    ResourceLimitError,
    RowCountLimitError,
)
from backend.app.core.logging import get_logger
from backend.app.schemas.data_contract import DataContract

logger = get_logger(__name__)


@dataclass(frozen=True)
class IngestionConfig:
    """Configurable safety limits and parsing options for CSV ingestion."""

    max_file_size_bytes: int = 100 * 1024 * 1024  # 100 MiB
    max_rows: int = 100_000
    max_columns: int = 100
    max_field_size_chars: int = 128 * 1024
    max_cells: int = 2_000_000
    max_estimated_dataframe_bytes: int = 256 * 1024 * 1024
    encoding: str = "utf-8"
    allow_empty_dataset: bool = False


def _inspect_csv_header(
    file_path: Path,
    encoding: str,
) -> list[str]:
    """Read and validate the raw CSV header before pandas mangles duplicate names.

    Pandas automatically renames duplicate headers (e.g. ``col,col`` ->
    ``col,col.1``). Inspecting the raw header with :mod:`csv` ensures exact
    duplicates are caught reliably.
    """
    try:
        with file_path.open("r", encoding=encoding, newline="") as handle:
            reader = csv.reader(handle, strict=True)
            try:
                raw_header = next(reader)
            except StopIteration as exc:
                raise EmptyFileError(
                    f"Dataset file '{file_path}' contains no header or data."
                ) from exc
    except UnicodeDecodeError as exc:
        raise MalformedCSVError(
            f"Dataset file '{file_path}' could not be decoded with '{encoding}': {exc}"
        ) from exc
    except csv.Error as exc:
        raise MalformedCSVError(f"Malformed CSV header in '{file_path}': {exc}") from exc

    if not raw_header or all(col.strip() == "" for col in raw_header):
        raise EmptyFileError(f"Dataset file '{file_path}' has an empty header row.")

    seen: set[str] = set()
    duplicates: list[str] = []
    for col in raw_header:
        if col in seen and col not in duplicates:
            duplicates.append(col)
        seen.add(col)

    if duplicates:
        raise DuplicateColumnError(
            f"Duplicate column names detected in '{file_path}': {duplicates}"
        )

    return raw_header


def load_csv(
    path: str | Path,
    contract: DataContract | None = None,
    *,
    config: IngestionConfig | None = None,
    include_ground_truth: bool = True,
) -> pd.DataFrame:
    """Load a CSV dataset from disk with strict validation.

    Args:
        path: Path to the CSV file.
        contract: Optional :class:`DataContract` used to validate required columns.
        config: Optional :class:`IngestionConfig` controlling limits and behavior.
        include_ground_truth: Whether ``ground_truth_column`` (if configured in
            ``contract``) is required to be present in the CSV header.

    Returns:
        Loaded :class:`pandas.DataFrame` without modifying the source file.

    Raises:
        DatasetNotFoundError: If the path does not exist or is not a file.
        FileSizeLimitError: If the file exceeds ``max_file_size_bytes``.
        EmptyFileError: If the file is 0 bytes or whitespace-only.
        DuplicateColumnError: If the header contains duplicate column names.
        MalformedCSVError: If the CSV cannot be parsed cleanly.
        EmptyDatasetError: If the file has a header but 0 rows (when
            ``allow_empty_dataset`` is False).
        RowCountLimitError: If the row count exceeds ``max_rows``.
        MissingRequiredColumnsError: If required contract columns are missing.
    """
    cfg = config or IngestionConfig()
    if (
        cfg.max_file_size_bytes <= 0
        or cfg.max_rows < 0
        or cfg.max_columns <= 0
        or cfg.max_field_size_chars <= 0
        or cfg.max_cells <= 0
        or cfg.max_estimated_dataframe_bytes <= 0
        or not cfg.encoding
    ):
        raise ValueError(
            "Ingestion limits must be positive, max_rows non-negative, and encoding set."
        )
    file_path = Path(path)

    if not file_path.exists() or not file_path.is_file():
        raise DatasetNotFoundError(
            f"Dataset file does not exist or is not a regular file: '{file_path}'"
        )

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise EmptyFileError(f"Dataset file '{file_path}' is empty (0 bytes).")

    if file_size > cfg.max_file_size_bytes:
        raise FileSizeLimitError(
            f"Dataset file '{file_path}' ({file_size} bytes) exceeds "
            f"max_file_size_bytes ({cfg.max_file_size_bytes} bytes)."
        )

    header = _inspect_csv_header(file_path, encoding=cfg.encoding)
    if len(header) > cfg.max_columns:
        raise ResourceLimitError(
            f"Dataset has {len(header)} columns; max_columns is {cfg.max_columns}."
        )

    # Check structure and row limit before pandas allocates a full DataFrame.
    try:
        with file_path.open("r", encoding=cfg.encoding, newline="") as handle:
            reader = csv.reader(handle, strict=True)
            next(reader)
            row_count = 0
            for row in reader:
                if not row:
                    continue  # pandas skips blank lines by default
                row_count += 1
                if len(row) != len(header):
                    raise MalformedCSVError(
                        f"CSV record at line {reader.line_num} has {len(row)} fields; "
                        f"expected {len(header)}."
                    )
                if row_count > cfg.max_rows:
                    raise RowCountLimitError(
                        f"Dataset '{file_path}' exceeds max_rows ({cfg.max_rows})."
                    )
                if row_count * len(header) > cfg.max_cells:
                    raise ResourceLimitError(
                        f"Dataset exceeds max_cells ({cfg.max_cells}) at record {row_count}."
                    )
                if any(len(field) > cfg.max_field_size_chars for field in row):
                    raise ResourceLimitError(
                        f"CSV field at line {reader.line_num} exceeds "
                        f"max_field_size_chars ({cfg.max_field_size_chars})."
                    )
    except csv.Error as exc:
        if "field larger than field limit" in str(exc):
            raise ResourceLimitError(
                f"CSV field exceeds Python CSV parser limit ({csv.field_size_limit()} chars)."
            ) from exc
        raise MalformedCSVError(f"Malformed CSV file '{file_path}': {exc}") from exc
    except UnicodeDecodeError as exc:
        raise MalformedCSVError(f"Malformed CSV file '{file_path}': {exc}") from exc

    if any(len(field) > cfg.max_field_size_chars for field in header):
        raise ResourceLimitError("CSV header field exceeds max_field_size_chars.")
    # Conservative planning estimate; pandas object columns can use more memory.
    estimated_bytes = 4 * file_size + 64 * row_count * len(header)
    if estimated_bytes > cfg.max_estimated_dataframe_bytes:
        raise ResourceLimitError(
            f"Estimated DataFrame memory {estimated_bytes} bytes exceeds "
            f"max_estimated_dataframe_bytes ({cfg.max_estimated_dataframe_bytes})."
        )

    # Validate row count and malformed structure via csv before/alongside pandas
    try:
        df = pd.read_csv(
            file_path,
            encoding=cfg.encoding,
            keep_default_na=True,
            on_bad_lines="error",
        )
    except EmptyDataError as exc:
        raise EmptyFileError(f"Dataset file '{file_path}' contains no data.") from exc
    except (ParserError, UnicodeDecodeError, ValueError) as exc:
        raise MalformedCSVError(f"Failed to parse CSV file '{file_path}': {exc}") from exc

    if len(df) == 0 and not cfg.allow_empty_dataset:
        raise EmptyDatasetError(
            f"Dataset file '{file_path}' contains headers ({len(header)} columns) "
            "but zero data rows."
        )

    if len(df) > cfg.max_rows:
        raise RowCountLimitError(
            f"Dataset '{file_path}' has {len(df)} rows, exceeding max_rows ({cfg.max_rows})."
        )

    if contract is not None:
        required = contract.required_columns(include_ground_truth=include_ground_truth)
        missing = [col for col in required if col not in df.columns]
        if missing:
            raise MissingRequiredColumnsError(
                f"Dataset '{file_path}' is missing required columns: {missing}"
            )

    logger.info(
        "Loaded CSV dataset",
        extra={
            "context": {
                "path": str(file_path),
                "rows": len(df),
                "columns": len(df.columns),
                "file_size_bytes": file_size,
            }
        },
    )
    return df


def load_reference_and_current(
    reference_path: str | Path,
    current_path: str | Path,
    contract: DataContract,
    *,
    config: IngestionConfig | None = None,
    current_include_ground_truth: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load both reference and current datasets against a shared data contract.

    By default, ``ground_truth_column`` is required on the reference dataset (if
    configured in ``FULL`` mode) and optional on the current dataset to support
    delayed or unlabeled production batches.
    """
    reference_df = load_csv(
        reference_path,
        contract=contract,
        config=config,
        include_ground_truth=True,
    )
    current_df = load_csv(
        current_path,
        contract=contract,
        config=config,
        include_ground_truth=current_include_ground_truth,
    )
    return reference_df, current_df
