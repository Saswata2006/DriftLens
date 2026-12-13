"""Tests for Benjamini-Hochberg FDR multiple hypothesis testing correction."""

from __future__ import annotations

import math

import pytest
from backend.engines.drift.correction import benjamini_hochberg


def test_benjamini_hochberg_known_example() -> None:
    # Known 4-test example: raw = [0.01, 0.04, 0.03, 0.20]
    # Sorted: (f1: 0.01, r=1), (f3: 0.03, r=2), (f2: 0.04, r=3), (f4: 0.20, r=4)
    # Raw BH: 0.01*4/1=0.04, 0.03*4/2=0.06, 0.04*4/3=0.053333..., 0.20*4/4=0.20
    # Monotone step-up: f4=0.20, f2=0.053333..., f3=min(0.06, 0.053333...)=0.053333..., f1=0.04
    raw = {"f1": 0.01, "f2": 0.04, "f3": 0.03, "f4": 0.20}
    adj = benjamini_hochberg(raw)

    assert adj["f1"] == pytest.approx(0.04)
    assert adj["f3"] == pytest.approx(0.04 * 4 / 3)
    assert adj["f2"] == pytest.approx(0.04 * 4 / 3)
    assert adj["f4"] == pytest.approx(0.20)


def test_benjamini_hochberg_handles_missing_invalid_zero_and_one() -> None:
    raw = {
        "zero": 0.0,
        "one": 1.0,
        "missing": None,
        "nan_val": float("nan"),
        "neg_val": -0.1,
        "gt_one": 1.2,
    }
    adj = benjamini_hochberg(raw)

    assert adj["zero"] == pytest.approx(0.0)
    assert adj["one"] == pytest.approx(1.0)
    assert adj["missing"] is None
    assert adj["nan_val"] is None
    assert adj["neg_val"] is None
    assert adj["gt_one"] is None


def test_benjamini_hochberg_monotonicity_preserved() -> None:
    raw = {"a": 0.002, "b": 0.008, "c": 0.039, "d": 0.041, "e": 0.42}
    adj = benjamini_hochberg(raw)

    ordered_keys = ["a", "b", "c", "d", "e"]
    adj_vals = [adj[k] for k in ordered_keys]
    assert all(v is not None and math.isfinite(v) for v in adj_vals)
    for left, right in zip(adj_vals[:-1], adj_vals[1:], strict=True):
        assert left <= right  # type: ignore[operator]
