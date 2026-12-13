"""Tests for binary classification performance metrics and confusion matrix."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import MetricStatus, MonitoringConfig
from backend.engines.monitoring.performance import evaluate_performance


def test_known_confusion_matrix_and_metrics_with_string_labels() -> None:
    # 40 samples: TP=15, FP=5, FN=4, TN=16
    # Accuracy = 31/40 = 0.775
    # Precision = 15/20 = 0.75
    # Recall = 15/19
    # Specificity = 16/21
    # F1 = 30 / (30 + 5 + 4) = 30/39
    y_true = ["yes"] * 19 + ["no"] * 21
    y_pred = ["yes"] * 15 + ["no"] * 4 + ["yes"] * 5 + ["no"] * 16
    probs = [0.85] * 15 + [0.30] * 4 + [0.70] * 5 + [0.15] * 16

    df = pd.DataFrame({"x": range(40), "prob": probs, "pred": y_pred, "actual": y_true})
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
        positive_label="yes",
        negative_label="no",
    )
    perf, cm = evaluate_performance(df, contract, MonitoringConfig(min_labeled_samples=30))

    assert perf.status == MetricStatus.AVAILABLE
    assert cm is not None
    assert cm.labels == ["no", "yes"]
    assert (cm.tn, cm.fp, cm.fn, cm.tp) == (16, 5, 4, 15)
    assert cm.raw_matrix == [[16, 5], [4, 15]]
    assert perf.accuracy == pytest.approx(31 / 40)
    assert perf.precision == pytest.approx(15 / 20)
    assert perf.recall == pytest.approx(15 / 19)
    assert perf.specificity == pytest.approx(16 / 21)
    assert perf.f1_score == pytest.approx(30 / 39)
    assert perf.balanced_accuracy == pytest.approx(0.5 * (15 / 19 + 16 / 21))


def test_single_class_actuals_and_undefined_denominators() -> None:
    df = pd.DataFrame(
        {
            "x": range(40),
            "prob": [0.0, 1.0] * 20,  # Exact 0 and 1 probabilities
            "pred": [0] * 40,  # No predicted positives
            "actual": [0] * 40,  # Single-class actuals
        }
    )
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
    )
    perf, cm = evaluate_performance(df, contract, MonitoringConfig(min_labeled_samples=30))

    assert perf.status == MetricStatus.PARTIAL
    assert cm is not None and cm.raw_matrix == [[40, 0], [0, 0]]
    assert perf.accuracy == pytest.approx(1.0)
    assert perf.specificity == pytest.approx(1.0)
    assert perf.precision is None
    assert perf.recall is None
    assert perf.f1_score is None
    assert perf.mcc is None
    assert perf.roc_auc is None
    assert perf.average_precision is None
    assert perf.log_loss is not None and np.isfinite(perf.log_loss)
    assert "roc_auc" in perf.unavailable_reasons
