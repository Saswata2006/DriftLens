"""Tests for categorical feature drift metrics."""

from __future__ import annotations

import numpy as np
import pandas as pd
from backend.app.schemas.drift import MissingValuePolicy
from backend.engines.drift.categorical import evaluate_categorical_feature


def test_categorical_distribution_change_and_unseen_rare() -> None:
    ref = pd.Series(["A"] * 1400 + ["B"] * 588 + ["RARE"] * 12)
    cur = pd.Series(["A"] * 400 + ["B"] * 1400 + ["UNSEEN"] * 200)

    out = evaluate_categorical_feature(ref, cur)
    assert out.computation_available is True
    assert out.unseen_categories == ["UNSEEN"]
    assert out.unseen_category_count == 200
    assert out.unseen_category_frequency == 0.1
    assert out.disappeared_categories == ["RARE"]
    assert out.rare_categories == ["RARE"]
    assert out.psi is not None and out.psi > 0.25
    assert out.chi2_assumptions_met is True
    assert out.chi2_p_value is not None and out.chi2_p_value < 0.01


def test_missing_marker_and_typed_categories_do_not_collide() -> None:
    ref = pd.Series(["__MISSING__"] * 40 + [1] * 40 + [None] * 40, dtype=object)
    cur = pd.Series(["__MISSING__"] * 40 + ["1"] * 40 + [None] * 40, dtype=object)
    out = evaluate_categorical_feature(
        ref, cur, missing_value_policy=MissingValuePolicy.AS_CATEGORY
    )
    assert out.category_count == 4
    assert out.unseen_category_count == 40
    assert out.psi is not None and out.psi > 0


def test_missing_value_policies_for_categorical() -> None:
    ref = pd.Series(["A"] * 40 + ["B"] * 40 + [np.nan] * 20)
    cur = pd.Series(["A"] * 40 + ["B"] * 40 + [np.nan] * 20)

    excluded = evaluate_categorical_feature(
        ref, cur, missing_value_policy=MissingValuePolicy.EXCLUDE
    )
    assert excluded.reference_count == 80
    assert excluded.reference_excluded_count == 20

    as_cat = evaluate_categorical_feature(
        ref, cur, missing_value_policy=MissingValuePolicy.AS_CATEGORY
    )
    assert as_cat.reference_count == 100
    assert as_cat.reference_excluded_count == 0
    assert as_cat.category_count == 3


def test_high_cardinality_marks_unavailable() -> None:
    ref = pd.Series([f"cat_{i}" for i in range(60)])
    cur = pd.Series([f"cat_{i}" for i in range(60)])

    out = evaluate_categorical_feature(ref, cur, min_samples=30, max_cardinality=50)
    assert out.computation_available is False
    assert out.category_count == 60


def test_chi2_assumption_failure_withholds_p_value_but_keeps_psi() -> None:
    # Many sparse categories with expected count < 5 violates Cochran's rule
    ref = pd.Series(["A"] * 45 + [f"rare_{i}" for i in range(15)])
    cur = pd.Series(["A"] * 45 + [f"rare_{i}" for i in range(15)])

    out = evaluate_categorical_feature(ref, cur, min_samples=30)
    assert out.computation_available is True
    assert out.chi2_assumptions_met is False
    assert out.chi2_p_value is None
    assert out.psi is not None
    assert out.jensen_shannon_distance is not None
