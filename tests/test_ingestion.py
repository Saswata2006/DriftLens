"""Tests for CSV data ingestion and validation."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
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
from backend.app.schemas.data_contract import DataContract
from backend.app.services.ingestion import (
    IngestionConfig,
    load_csv,
    load_reference_and_current,
)


def test_valid_csv_ingestion(
    tmp_path: Path, sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    csv_path = tmp_path / "valid.csv"
    sample_reference_df.to_csv(csv_path, index=False)

    loaded = load_csv(csv_path, contract=sample_contract)
    assert len(loaded) == 4
    assert list(loaded.columns) == list(sample_reference_df.columns)


def test_missing_file_raises_not_found(tmp_path: Path) -> None:
    with pytest.raises(DatasetNotFoundError):
        load_csv(tmp_path / "does_not_exist.csv")


def test_empty_file_raises_empty_file_error(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.csv"
    empty_file.write_text("", encoding="utf-8")

    with pytest.raises(EmptyFileError):
        load_csv(empty_file)


def test_header_only_raises_empty_dataset_error(tmp_path: Path) -> None:
    header_only = tmp_path / "header_only.csv"
    header_only.write_text("age,income\n", encoding="utf-8")

    with pytest.raises(EmptyDatasetError):
        load_csv(header_only)

    allowed = load_csv(
        header_only,
        config=IngestionConfig(allow_empty_dataset=True),
    )
    assert len(allowed) == 0
    assert list(allowed.columns) == ["age", "income"]


def test_malformed_csv_raises_malformed_error(tmp_path: Path) -> None:
    malformed = tmp_path / "malformed.csv"
    malformed.write_text("age,income\n30,50000\n40,60000,extra_col\n", encoding="utf-8")

    with pytest.raises(MalformedCSVError):
        load_csv(malformed)


def test_short_record_rejected(tmp_path: Path) -> None:
    path = tmp_path / "short.csv"
    path.write_text("age,income\n30,50000\n40\n", encoding="utf-8")
    with pytest.raises(MalformedCSVError, match="expected 2"):
        load_csv(path)


def test_row_limit_checked_before_pandas_parse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "large.csv"
    path.write_text("age\n1\n2\n", encoding="utf-8")

    def unexpected_parse(*args: object, **kwargs: object) -> None:
        raise AssertionError("pandas parsed an over-limit file")

    monkeypatch.setattr(pd, "read_csv", unexpected_parse)
    with pytest.raises(RowCountLimitError):
        load_csv(path, config=IngestionConfig(max_rows=1))


@pytest.mark.parametrize(
    ("content", "config", "error"),
    [
        ("a,b,c\n1,2,3\n", IngestionConfig(max_columns=2), ResourceLimitError),
        ("a\nabcde\n", IngestionConfig(max_field_size_chars=4), ResourceLimitError),
        ("a,b\n1,2\n3,4\n", IngestionConfig(max_cells=3), ResourceLimitError),
        ("a\n1\n", IngestionConfig(max_estimated_dataframe_bytes=1), ResourceLimitError),
    ],
)
def test_resource_limits(
    tmp_path: Path, content: str, config: IngestionConfig, error: type[Exception]
) -> None:
    path = tmp_path / "limited.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(error):
        load_csv(path, config=config)


def test_quoted_multiline_and_near_limits(tmp_path: Path) -> None:
    path = tmp_path / "quoted.csv"
    path.write_text('a,b\n"line 1\nline 2",x\n', encoding="utf-8")
    data = load_csv(
        path,
        config=IngestionConfig(
            max_file_size_bytes=path.stat().st_size,
            max_rows=1,
            max_columns=2,
            max_cells=2,
            max_field_size_chars=13,
        ),
    )
    assert data.loc[0, "a"] == "line 1\nline 2"


def test_invalid_encoding(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_bytes(b"a\n\xff\n")
    with pytest.raises(MalformedCSVError):
        load_csv(path)


@pytest.mark.parametrize("override", [{"max_columns": 0}, {"max_cells": 0}, {"max_rows": -1}])
def test_invalid_resource_configuration(tmp_path: Path, override: dict[str, int]) -> None:
    with pytest.raises(ValueError, match="Ingestion limits"):
        load_csv(tmp_path / "unused.csv", config=IngestionConfig(**override))


def test_duplicate_headers_detected_before_pandas_mangling(tmp_path: Path) -> None:
    dup_file = tmp_path / "dup_headers.csv"
    dup_file.write_text("age,income,age\n30,50000,31\n", encoding="utf-8")

    with pytest.raises(DuplicateColumnError, match="age"):
        load_csv(dup_file)


def test_missing_required_columns_raises_error(
    tmp_path: Path, sample_contract: DataContract
) -> None:
    incomplete = tmp_path / "incomplete.csv"
    incomplete.write_text("record_id,age\nR-1,30\n", encoding="utf-8")

    with pytest.raises(MissingRequiredColumnsError, match="income"):
        load_csv(incomplete, contract=sample_contract)


def test_file_size_and_row_count_limits(tmp_path: Path, sample_reference_df: pd.DataFrame) -> None:
    csv_path = tmp_path / "limited.csv"
    sample_reference_df.to_csv(csv_path, index=False)

    with pytest.raises(FileSizeLimitError):
        load_csv(csv_path, config=IngestionConfig(max_file_size_bytes=10))

    with pytest.raises(RowCountLimitError):
        load_csv(csv_path, config=IngestionConfig(max_rows=2))


def test_load_reference_and_current_allows_unlabeled_current(
    tmp_path: Path, sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    ref_path = tmp_path / "ref.csv"
    cur_path = tmp_path / "cur.csv"

    sample_reference_df.to_csv(ref_path, index=False)
    sample_reference_df.drop(columns=["actual"]).to_csv(cur_path, index=False)

    ref_df, cur_df = load_reference_and_current(ref_path, cur_path, sample_contract)
    assert len(ref_df) == 4
    assert len(cur_df) == 4
    assert "actual" not in cur_df.columns
