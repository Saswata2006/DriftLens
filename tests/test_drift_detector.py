"""Tests for DriftDetector, configuration overrides, aggregation, and serialization."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.drift import (
    DriftConfig,
    DriftStatus,
    FeatureDriftOverride,
)
from backend.engines.drift import DriftDetector
from pydantic import ValidationError


def _make_df(n: int = 200, seed: int = 1, shift: float = 0.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "record_id": [f"ID-{seed}-{i}" for i in range(n)],
            "x_num": rng.normal(loc=0.0 + shift, scale=1.0, size=n),
            "x_cat": rng.choice(["A", "B", "C"], size=n, p=[0.6, 0.3, 0.1]),
            "probability": np.clip(rng.uniform(0.0, 1.0, size=n), 0.0, 1.0),
            "prediction": rng.integers(0, 2, size=n),
            "actual": rng.integers(0, 2, size=n),
            "timestamp": ["2026-01-01T00:00:00+00:00"] * n,
        }
    )


def _contract(mode: MonitoringMode = MonitoringMode.FULL) -> DataContract:
    return DataContract(
        monitoring_mode=mode,
        record_id_column="record_id",
        numerical_features=["x_num"],
        categorical_features=["x_cat"],
        probability_column="probability",
        prediction_column="prediction",
        ground_truth_column="actual" if mode == MonitoringMode.FULL else None,
        timestamp_column="timestamp",
    )


def test_drift_config_rejects_inverted_thresholds() -> None:
    with pytest.raises(ValidationError):
        DriftConfig(psi_moderate_threshold=0.3, psi_significant_threshold=0.1)


def test_metadata_excluded_and_ground_truth_invariance() -> None:
    ref = _make_df(200, seed=1, shift=0.0)
    cur_labeled = _make_df(200, seed=2, shift=2.5)
    cur_unlabeled = cur_labeled.copy()
    cur_unlabeled["actual"] = np.nan

    detector = DriftDetector()
    rep_labeled = detector.detect(ref, cur_labeled, _contract(MonitoringMode.FULL))
    rep_unlabeled = detector.detect(ref, cur_unlabeled, _contract(MonitoringMode.FULL))

    names = {r.feature_name for r in rep_labeled.feature_results}
    assert names == {"x_num", "x_cat"}
    assert rep_labeled.drifted_features == rep_unlabeled.drifted_features
    for r1, r2 in zip(rep_labeled.feature_results, rep_unlabeled.feature_results, strict=True):
        assert r1.metrics == r2.metrics
        assert r1.adjusted_p_value == r2.adjusted_p_value
        assert r1.status == r2.status


def test_feature_specific_overrides_respected() -> None:
    ref = _make_df(200, seed=1, shift=0.0)
    cur = _make_df(200, seed=2, shift=2.0)

    strict_cfg = DriftConfig(
        feature_overrides={
            "x_num": FeatureDriftOverride(
                psi_moderate_threshold=100.0,
                psi_significant_threshold=200.0,
                js_moderate_threshold=0.99,
                js_significant_threshold=0.99,
                ks_effect_threshold=0.99,
            )
        }
    )
    report = DriftDetector().detect(ref, cur, _contract(), config=strict_cfg)
    x_num = next(r for r in report.feature_results if r.feature_name == "x_num")
    assert x_num.status == DriftStatus.STABLE


def test_unavailable_features_prevent_healthy_status() -> None:
    ref = _make_df(20, seed=1)  # < default min_samples=30
    cur = _make_df(20, seed=2)

    report = DriftDetector().detect(ref, cur, _contract())
    assert report.evaluated_features == 0
    assert report.insufficient_data_count == 2
    assert report.dataset_status == DriftStatus.INSUFFICIENT_DATA


def test_strict_json_serialization_and_determinism() -> None:
    ref = _make_df(250, seed=10)
    cur = _make_df(250, seed=11, shift=1.5)
    detector = DriftDetector()

    rep_a = detector.detect(ref, cur, _contract())
    rep_b = detector.detect(ref, cur, _contract())

    json_a = rep_a.to_json_dict()
    json_b = rep_b.to_json_dict()
    assert json_a == json_b
    serialized = json.dumps(json_a, allow_nan=False)
    assert "x_num" in serialized


def test_blocking_quality_errors_are_explicit() -> None:
    ref = _make_df(seed=1)
    cur = _make_df(seed=2)
    cur.loc[1, "record_id"] = cur.loc[0, "record_id"]
    report = DriftDetector().detect(ref, cur, _contract())
    assert report.current_quality_valid is False
    assert any("duplicate" in item.lower() for item in report.quality_blocking_errors)


def test_feature_override_revalidates_combined_thresholds() -> None:
    cfg = DriftConfig(
        psi_significant_threshold=0.25,
        feature_overrides={"x_num": FeatureDriftOverride(psi_moderate_threshold=0.3)},
    )
    with pytest.raises(ValidationError, match="psi_significant_threshold"):
        cfg.resolve_for_feature("x_num")
