"""Tests for shared distribution binning, smoothing, PSI, and JS distance."""

from __future__ import annotations

import numpy as np
import pytest
from backend.engines.drift.distribution import (
    build_numerical_distributions,
    compute_jensen_shannon_distance,
    compute_psi,
    smooth_and_normalize,
)


def test_smooth_and_normalize_handles_zeros_and_sums_to_one() -> None:
    counts = np.array([100, 0, 50, 0])
    probs = smooth_and_normalize(counts, epsilon=1e-6)
    assert np.all(probs > 0.0)
    assert np.isclose(np.sum(probs), 1.0)


def test_psi_nonnegativity_and_zero_for_identical() -> None:
    p = smooth_and_normalize(np.array([20, 30, 50]), epsilon=1e-6)
    q = smooth_and_normalize(np.array([50, 10, 40]), epsilon=1e-6)

    assert compute_psi(p, p) == pytest.approx(0.0, abs=1e-12)
    assert compute_psi(p, q) >= 0.0
    assert compute_psi(p, q) > 0.0


def test_jensen_shannon_distance_symmetry_and_bounds() -> None:
    p = smooth_and_normalize(np.array([90, 10, 0]), epsilon=1e-6)
    q = smooth_and_normalize(np.array([0, 10, 90]), epsilon=1e-6)

    js_pq = compute_jensen_shannon_distance(p, q)
    js_qp = compute_jensen_shannon_distance(q, p)

    assert js_pq == pytest.approx(js_qp, abs=1e-12)
    assert 0.0 <= js_pq <= 1.0
    assert compute_jensen_shannon_distance(p, p) == pytest.approx(0.0, abs=1e-12)


def test_duplicate_quantile_boundaries_and_constant_reference() -> None:
    # Many repeated zeros cause duplicate quantile boundaries
    ref = np.array([0.0] * 80 + [1.0, 2.0, 3.0, 4.0] * 5)
    cur = np.array([0.0] * 60 + [1.0, 2.0, 3.0, 4.0] * 10)
    binned = build_numerical_distributions(ref, cur, num_bins=10, epsilon=1e-6)
    assert binned.duplicate_edges_collapsed is True
    assert binned.effective_bins < 10
    assert np.isclose(np.sum(binned.ref_probs), 1.0)
    assert np.isclose(np.sum(binned.cur_probs), 1.0)

    # Constant reference
    const_ref = np.full(50, 42.0)
    shifted_cur = np.array([42.0] * 30 + [99.0] * 20)
    const_binned = build_numerical_distributions(const_ref, shifted_cur, num_bins=10, epsilon=1e-6)
    assert const_binned.is_constant_reference is True
    assert compute_psi(const_binned.ref_probs, const_binned.cur_probs) > 0.0


def test_out_of_range_current_values_retained_and_counted() -> None:
    ref = np.linspace(10.0, 20.0, 100)
    cur = np.concatenate(([1.0, 2.0], np.linspace(10.0, 20.0, 96), [50.0, 60.0]))
    binned = build_numerical_distributions(ref, cur, num_bins=5, epsilon=1e-6)

    assert binned.out_of_range_low_count == 2
    assert binned.out_of_range_high_count == 2
    assert np.isclose(np.sum(binned.cur_probs), 1.0)
