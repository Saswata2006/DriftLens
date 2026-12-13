"""Tests for numerical feature drift metrics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from backend.engines.drift.numerical import evaluate_numerical_feature


def test_identical_numerical_distributions() -> None:
    rng = np.random.default_rng(1)
    s = pd.Series(rng.normal(0.0, 1.0, size=500))
    out = evaluate_numerical_feature(s, s.copy())

    assert out.computation_available is True
    assert out.ks_statistic == pytest.approx(0.0, abs=1e-12)
    assert out.ks_p_value == pytest.approx(1.0, abs=1e-12)
    assert out.psi == pytest.approx(0.0, abs=1e-12)
    assert out.wasserstein_distance == pytest.approx(0.0, abs=1e-12)
    assert out.jensen_shannon_distance == pytest.approx(0.0, abs=1e-12)


def test_independently_sampled_stable_populations() -> None:
    rng_ref = np.random.default_rng(10)
    rng_cur = np.random.default_rng(20)
    ref = pd.Series(rng_ref.normal(50.0, 10.0, size=1000))
    cur = pd.Series(rng_cur.normal(50.0, 10.0, size=1000))

    out = evaluate_numerical_feature(ref, cur)
    assert out.computation_available is True
    assert out.psi is not None and out.psi < 0.1
    assert out.jensen_shannon_distance is not None and out.jensen_shannon_distance < 0.1


def test_strong_distribution_shift_and_known_wasserstein() -> None:
    ref = pd.Series(np.linspace(0.0, 10.0, 200))
    cur = ref + 5.0  # Exact shift of +5.0 -> Wasserstein distance must be 5.0

    out = evaluate_numerical_feature(ref, cur)
    assert out.computation_available is True
    assert out.wasserstein_distance == pytest.approx(5.0, abs=1e-9)
    assert out.ks_statistic is not None and out.ks_statistic >= 0.45
    assert out.ks_p_value is not None and out.ks_p_value < 1e-10
    assert out.psi is not None and out.psi > 0.25


def test_distribution_shape_change_same_mean() -> None:
    rng = np.random.default_rng(42)
    ref = pd.Series(rng.normal(0.0, 1.0, size=1000))
    cur = pd.Series(rng.normal(0.0, 4.0, size=1000))  # Same mean, 4x std

    out = evaluate_numerical_feature(ref, cur)
    assert out.computation_available is True
    assert out.psi is not None and out.psi > 0.25
    assert out.ks_p_value is not None and out.ks_p_value < 0.01


def test_constant_numerical_feature_zero_scale() -> None:
    ref = pd.Series([5.0] * 100)
    cur = pd.Series([5.0] * 100)
    out = evaluate_numerical_feature(ref, cur)

    assert out.computation_available is True
    assert out.is_constant_reference is True
    assert out.wasserstein_distance == pytest.approx(0.0)
    assert out.normalized_wasserstein is None


def test_missing_infinite_and_insufficient_samples() -> None:
    ref = pd.Series([1.0, 2.0, np.nan, np.inf] * 15)  # 30 finite
    cur = pd.Series([1.0, np.nan] * 10)  # 10 finite (< min_samples=30)

    out = evaluate_numerical_feature(ref, cur, min_samples=30)
    assert out.computation_available is False
    assert out.reference_count == 30
    assert out.reference_missing_count == 15
    assert out.reference_excluded_count == 30
    assert out.current_count == 10
    assert out.current_missing_count == 10
