"""Tests for the DriftLens DataQualityEngine."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.engines.data_quality import DataQualityEngine


def test_clean_dataset_passes_quality_check(
    sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    engine = DataQualityEngine()
    report = engine.evaluate(
        sample_reference_df,
        sample_contract,
        reference_df=sample_reference_df,
        dataset_role="current",
    )
    assert report.is_valid is True
    assert report.row_count == 4
    assert report.column_count == 8
    assert report.blocking_errors == []
    assert report.schema_compatible is True
    assert report.ground_truth_coverage_pct == 100.0


def test_empty_dataframe_handled_safely(sample_contract: DataContract) -> None:
    engine = DataQualityEngine()
    empty_df = pd.DataFrame(columns=sample_contract.required_columns())
    report = engine.evaluate(empty_df, sample_contract)

    assert report.is_valid is False
    assert report.row_count == 0
    assert any(err.code == "EMPTY_DATASET" for err in report.blocking_errors)


def test_feature_schema_mismatch_detected(
    sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    engine = DataQualityEngine()
    mismatched_df = sample_reference_df.copy()
    mismatched_df["income"] = mismatched_df["income"].astype(str)

    report = engine.evaluate(mismatched_df, sample_contract, reference_df=sample_reference_df)
    assert report.is_valid is False
    assert report.schema_compatible is False
    assert any(err.code == "SCHEMA_MISMATCH" for err in report.blocking_errors)


def test_numerical_conversion_failures_and_infinities(
    sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    engine = DataQualityEngine()
    bad_df = sample_reference_df.copy()
    bad_df["income"] = bad_df["income"].astype(object)
    bad_df.loc[0, "income"] = "not_a_number"
    bad_df["age"] = bad_df["age"].astype(float)
    bad_df.loc[1, "age"] = np.inf

    report = engine.evaluate(bad_df, sample_contract)
    assert report.is_valid is False
    assert report.numerical_conversion_failures["income"] == 1
    assert report.infinite_values["age"] == 1


def test_missing_values_and_duplicate_rows_are_warnings(
    sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    engine = DataQualityEngine()
    df_with_dups = pd.concat(
        [sample_reference_df, sample_reference_df.iloc[[0]]], ignore_index=True
    )
    df_with_dups.loc[1, "income"] = np.nan

    # Also triggers duplicate record IDs (blocking) because record_id was duplicated
    report = engine.evaluate(df_with_dups, sample_contract)
    assert report.missing_values["income"] == 1
    assert report.missing_value_percentages["income"] == 20.0
    assert report.duplicate_row_count == 1
    assert report.duplicate_record_id_count == 1
    assert any(w.code == "MISSING_VALUES" for w in report.warnings)
    assert any(w.code == "DUPLICATE_ROWS" for w in report.warnings)
    assert any(e.code == "DUPLICATE_RECORD_IDS" for e in report.blocking_errors)


def test_duplicate_rows_warning_without_record_id(sample_reference_df: pd.DataFrame) -> None:
    contract = DataContract(
        monitoring_mode=MonitoringMode.FEATURES_ONLY,
        numerical_features=["age", "income"],
        categorical_features=["employment_type"],
    )
    df = pd.concat(
        [
            sample_reference_df[["age", "income", "employment_type"]],
            sample_reference_df[["age", "income", "employment_type"]].iloc[[0]],
        ],
        ignore_index=True,
    )
    report = DataQualityEngine().evaluate(df, contract)
    assert report.is_valid is True
    assert report.duplicate_row_count == 1
    assert any(w.code == "DUPLICATE_ROWS" for w in report.warnings)


def test_invalid_probabilities_and_labels(
    sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    bad_df = sample_reference_df.copy()
    bad_df.loc[0, "probability"] = 1.2
    bad_df.loc[1, "probability"] = -0.1
    bad_df["prediction"] = bad_df["prediction"].astype(object)
    bad_df.loc[0, "prediction"] = 2
    bad_df["actual"] = bad_df["actual"].astype(object)
    bad_df.loc[1, "actual"] = "invalid_lbl"

    report = DataQualityEngine().evaluate(bad_df, sample_contract)
    assert report.is_valid is False
    assert report.invalid_probability_count == 2
    assert report.invalid_prediction_label_count == 1
    assert report.invalid_ground_truth_label_count == 1


def test_unseen_categorical_values_warning(
    sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    cur_df = sample_reference_df.copy()
    cur_df.loc[0, "employment_type"] = "unseen_category"

    report = DataQualityEngine().evaluate(cur_df, sample_contract, reference_df=sample_reference_df)
    assert report.is_valid is True
    assert report.unexpected_categorical_values == {"employment_type": ["unseen_category"]}
    assert any(w.code == "UNEXPECTED_CATEGORICAL_VALUES" for w in report.warnings)


def test_optional_and_partial_ground_truth_coverage(
    sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    engine = DataQualityEngine()

    # Partial coverage (50%)
    partial_df = sample_reference_df.copy()
    partial_df.loc[0:1, "actual"] = np.nan
    partial_report = engine.evaluate(partial_df, sample_contract)
    assert partial_report.is_valid is True
    assert partial_report.ground_truth_coverage_count == 2
    assert partial_report.ground_truth_coverage_pct == 50.0
    assert any(w.code == "PARTIAL_GROUND_TRUTH_COVERAGE" for w in partial_report.warnings)

    # Zero coverage (all NaN)
    unlabeled_df = sample_reference_df.copy()
    unlabeled_df["actual"] = np.nan
    unlabeled_report = engine.evaluate(unlabeled_df, sample_contract)
    assert unlabeled_report.is_valid is True
    assert unlabeled_report.ground_truth_coverage_count == 0
    assert unlabeled_report.ground_truth_coverage_pct == 0.0
    assert any(w.code == "MISSING_GROUND_TRUTH_LABELS" for w in unlabeled_report.warnings)

    # Absent ground-truth column
    absent_df = sample_reference_df.drop(columns=["actual"])
    absent_report = engine.evaluate(absent_df, sample_contract)
    assert absent_report.is_valid is True
    assert absent_report.ground_truth_coverage_count == 0
    assert any(w.code == "GROUND_TRUTH_COLUMN_ABSENT" for w in absent_report.warnings)


def test_features_only_monitoring_ignores_extra_columns(
    sample_reference_df: pd.DataFrame,
) -> None:
    contract = DataContract(
        monitoring_mode=MonitoringMode.FEATURES_ONLY,
        numerical_features=["age", "income"],
        categorical_features=["employment_type"],
    )
    report = DataQualityEngine().evaluate(sample_reference_df, contract)
    assert report.is_valid is True
    assert "probability" in report.additional_columns
    assert report.ground_truth_coverage_count is None


def test_quality_report_json_serializable(
    sample_contract: DataContract, sample_reference_df: pd.DataFrame
) -> None:
    report = DataQualityEngine().evaluate(sample_reference_df, sample_contract)
    serialized = json.dumps(report.to_json_dict())
    parsed = json.loads(serialized)
    assert parsed["row_count"] == 4
    assert parsed["is_valid"] is True
