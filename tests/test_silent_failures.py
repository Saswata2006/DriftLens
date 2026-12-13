"""Tests for silent failure detection (confirmed high-confidence errors)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import MetricStatus, MonitoringConfig
from backend.engines.monitoring.silent_failures import detect_silent_failures


def _contract() -> DataContract:
    return DataContract(
        monitoring_mode=MonitoringMode.FULL,
        record_id_column="record_id",
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
    )


def test_silent_failure_threshold_sorting_and_unlabeled_exclusion() -> None:
    # Row 0: p=0.95, pred=1, actual=0 -> HC FP (conf=0.95)
    # Row 1: p=0.05, pred=0, actual=1 -> HC FN (conf=0.95, tie-breaker row_index 1 > 0)
    # Row 2: p=0.98, pred=1, actual=NaN -> Unlabeled! Must NEVER be counted as confirmed error
    # Row 3: p=0.89, pred=1, actual=0 -> Below 0.90 threshold
    # Row 4: p=0.99, pred=1, actual=0 -> HC FP (conf=0.99, sorted first!)
    df = pd.DataFrame(
        {
            "record_id": ["ID-0", "ID-1", "ID-2", "ID-3", "ID-4"],
            "x": [1.0, 2.0, 3.0, 4.0, 5.0],
            "prob": [0.95, 0.05, 0.98, 0.89, 0.99],
            "pred": [1, 0, 1, 1, 1],
            "actual": [0.0, 1.0, np.nan, 0.0, 0.0],
        }
    )
    cfg = MonitoringConfig(high_confidence_threshold=0.90, max_failure_records=2)
    res = detect_silent_failures(df, _contract(), cfg)

    assert res.status == MetricStatus.AVAILABLE
    assert res.total_records == 5
    assert res.labeled_eligible_records == 4
    assert res.high_confidence_labeled_records == 3
    assert res.high_confidence_incorrect_count == 3
    assert res.false_positive_count == 2
    assert res.false_negative_count == 1
    assert res.high_confidence_error_rate == pytest.approx(1.0)
    assert res.silent_failure_rate == pytest.approx(3 / 4)
    assert len(res.top_failures) == 2
    assert res.top_failures[0].record_id == "ID-4"
    assert res.top_failures[1].record_id == "ID-0"


def test_zero_high_confidence_eligible_records() -> None:
    df = pd.DataFrame(
        {
            "record_id": ["A", "B"],
            "x": [1.0, 2.0],
            "prob": [0.70, 0.30],
            "pred": [1, 0],
            "actual": [1, 0],
        }
    )
    res = detect_silent_failures(df, _contract(), MonitoringConfig(high_confidence_threshold=0.90))
    assert res.status == MetricStatus.PARTIAL
    assert res.high_confidence_labeled_records == 0
    assert res.high_confidence_error_rate is None
