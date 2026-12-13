"""Tests for the model-agnostic DataContract schema."""

from __future__ import annotations

import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from pydantic import ValidationError


def test_features_only_mode_valid() -> None:
    contract = DataContract(
        monitoring_mode=MonitoringMode.FEATURES_ONLY,
        numerical_features=["age", "income"],
        categorical_features=["employment_type"],
    )
    assert contract.feature_columns == ["age", "income", "employment_type"]
    assert contract.required_columns() == ["age", "income", "employment_type"]


def test_features_and_predictions_requires_prob_and_pred() -> None:
    with pytest.raises(ValidationError, match="features_and_predictions"):
        DataContract(
            monitoring_mode=MonitoringMode.FEATURES_AND_PREDICTIONS,
            numerical_features=["age"],
            probability_column="prob",
        )


def test_full_mode_requires_ground_truth_column() -> None:
    with pytest.raises(ValidationError, match="full"):
        DataContract(
            monitoring_mode=MonitoringMode.FULL,
            numerical_features=["age"],
            probability_column="prob",
            prediction_column="pred",
        )


def test_excludes_metadata_from_feature_columns() -> None:
    with pytest.raises(ValidationError, match="excluded from feature columns"):
        DataContract(
            monitoring_mode=MonitoringMode.FEATURES_ONLY,
            record_id_column="record_id",
            numerical_features=["record_id", "age"],
        )


def test_rejects_overlap_between_numerical_and_categorical() -> None:
    with pytest.raises(ValidationError, match="both numerical and categorical"):
        DataContract(
            monitoring_mode=MonitoringMode.FEATURES_ONLY,
            numerical_features=["age"],
            categorical_features=["age"],
        )


def test_rejects_identical_positive_and_negative_labels() -> None:
    with pytest.raises(ValidationError, match="distinct"):
        DataContract(
            monitoring_mode=MonitoringMode.FEATURES_ONLY,
            numerical_features=["age"],
            positive_label="default",
            negative_label="default",
        )


def test_custom_string_labels_and_required_columns() -> None:
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        record_id_column="id",
        numerical_features=["x1"],
        probability_column="p_yes",
        prediction_column="pred",
        ground_truth_column="y_true",
        positive_label="yes",
        negative_label="no",
    )
    assert contract.valid_labels == ("no", "yes")
    assert "y_true" in contract.required_columns(include_ground_truth=True)
    assert "y_true" not in contract.required_columns(include_ground_truth=False)
