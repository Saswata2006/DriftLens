"""Tests for probability calibration (ECE, MCE, Brier, log loss, empty bins)."""

from __future__ import annotations

import pandas as pd
import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import MetricStatus, MonitoringConfig
from backend.engines.monitoring.calibration import evaluate_calibration


def test_ece_manual_calculation_and_empty_bins() -> None:
    # 40 observations across 2 bins out of 5 ([0,0.2), [0.2,0.4), [0.4,0.6), [0.6,0.8), [0.8,1.0])
    # Bin 0 ([0.0, 0.2)): 20 obs with prob=0.1, 2 positives -> obs=0.10, gap=0.0
    # Bin 4 ([0.8, 1.0]): 20 obs with prob=0.9, 14 positives -> obs=0.70, gap=0.20
    # ECE = (20/40)*0.0 + (20/40)*0.20 = 0.10, MCE = 0.20
    # Bins 1, 2, 3 are empty -> None (never 0.0!)
    probs = [0.1] * 20 + [0.9] * 20
    actuals = [1] * 2 + [0] * 18 + [1] * 14 + [0] * 6
    df = pd.DataFrame({"x": range(40), "prob": probs, "pred": [0] * 40, "actual": actuals})

    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
    )
    cfg = MonitoringConfig(calibration_bins=5, min_labeled_samples=30)
    cal = evaluate_calibration(df, contract, cfg)

    assert cal.status == MetricStatus.AVAILABLE
    assert cal.ece == pytest.approx(0.10, abs=1e-12)
    assert cal.mce == pytest.approx(0.20, abs=1e-12)
    assert any("sampling noise" in warning for warning in cal.warnings)
    assert cal.bins[1].count == 0
    assert cal.bins[1].observed_positive_frequency is None
    assert cal.bins[1].absolute_gap is None
    assert cal.brier_score is not None
    assert cal.log_loss is not None


def test_calibration_handles_exact_zero_and_one_probabilities() -> None:
    df = pd.DataFrame(
        {
            "x": range(40),
            "prob": [0.0] * 20 + [1.0] * 20,
            "pred": [0] * 20 + [1] * 20,
            "actual": [0] * 20 + [1] * 20,
        }
    )
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
    )
    cal = evaluate_calibration(df, contract, MonitoringConfig(calibration_bins=5))
    assert cal.ece == pytest.approx(0.0, abs=1e-12)
    assert cal.brier_score == pytest.approx(0.0, abs=1e-12)
