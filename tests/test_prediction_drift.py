"""Tests for prediction, probability, and confidence drift."""

from __future__ import annotations

import numpy as np
import pandas as pd
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import MetricStatus, MonitoringConfig
from backend.engines.monitoring.prediction_drift import evaluate_model_output_drift


def test_prediction_and_confidence_drift_detected() -> None:
    rng = np.random.default_rng(7)
    n = 400
    ref_probs = rng.uniform(0.1, 0.4, size=n)
    cur_probs = rng.uniform(0.6, 0.95, size=n)

    ref_df = pd.DataFrame(
        {
            "x": rng.normal(size=n),
            "prob": ref_probs,
            "pred": (ref_probs >= 0.5).astype(int),
        }
    )
    cur_df = pd.DataFrame(
        {
            "x": rng.normal(size=n),
            "prob": cur_probs,
            "pred": (cur_probs >= 0.5).astype(int),
        }
    )
    contract = DataContract(
        monitoring_mode=MonitoringMode.FEATURES_AND_PREDICTIONS,
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
    )
    pred_d, prob_d, conf_d = evaluate_model_output_drift(
        ref_df, cur_df, contract, MonitoringConfig()
    )

    assert pred_d.status == MetricStatus.AVAILABLE
    assert pred_d.drift_detected is True
    assert pred_d.positive_rate_diff == 1.0
    assert pred_d.adjusted_p_value is not None and pred_d.adjusted_p_value < 0.05

    assert prob_d.status == MetricStatus.AVAILABLE
    assert prob_d.drift_detected is True
    assert prob_d.adjusted_p_value is not None and prob_d.adjusted_p_value < 0.05

    assert conf_d.status == MetricStatus.AVAILABLE
    assert conf_d.current_summary is not None
    assert conf_d.current_summary.high_confidence_frequency is not None
