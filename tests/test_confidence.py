"""Tests for predicted-class confidence and binary label encoding."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.engines.monitoring.confidence import compute_predicted_class_confidence


def test_confidence_both_classes_string_labels_and_below_half() -> None:
    contract = DataContract(
        monitoring_mode=MonitoringMode.FEATURES_AND_PREDICTIONS,
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
        positive_label="default",
        negative_label="paid",
    )
    # Custom threshold policy: row 1 has p=0.40 yet predicted "default" -> confidence = 0.40 (< 0.5)
    # Row 2 has p=0.20 and predicted "paid" -> confidence = 1 - 0.20 = 0.80
    df = pd.DataFrame(
        {
            "x": [1.0, 2.0, 3.0],
            "prob": [0.90, 0.40, 0.20],
            "pred": ["default", "default", "paid"],
        }
    )
    original = df.copy()
    res = compute_predicted_class_confidence(df, contract)

    pd.testing.assert_frame_equal(df, original)  # No mutation
    assert res.valid_count == 3
    assert res.confidence.iloc[0] == pytest.approx(0.90)
    assert res.confidence.iloc[1] == pytest.approx(0.40)
    assert res.confidence.iloc[2] == pytest.approx(0.80)


def test_confidence_validates_probabilities_and_missing_metadata() -> None:
    contract = DataContract(
        monitoring_mode=MonitoringMode.FEATURES_AND_PREDICTIONS,
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
    )
    df = pd.DataFrame(
        {
            "x": [1.0, 2.0, 3.0, 4.0],
            "prob": [0.8, 1.2, np.nan, 0.3],
            "pred": [1, 1, 0, "bad"],
        }
    )
    res = compute_predicted_class_confidence(df, contract)
    assert res.valid_count == 1
    assert res.missing_count == 1
    assert res.invalid_count == 2
    assert res.confidence.iloc[0] == pytest.approx(0.8)
    assert np.isnan(res.confidence.iloc[1])
