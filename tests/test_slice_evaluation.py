"""Tests for Wilson intervals, slice evaluation, population shifts, and error contributions."""

from __future__ import annotations

import pandas as pd
import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import MonitoringConfig
from backend.app.schemas.slices import (
    SliceCondition,
    SliceConfig,
    SliceDefinition,
    SliceOperator,
    SliceSupportStatus,
)
from backend.engines.slicing.evaluator import evaluate_slice, wilson_confidence_interval


def test_wilson_confidence_interval_known_example() -> None:
    # 80 successes out of 100 at 95% CI:
    # z=1.95996 -> p=0.80, center=(0.8 + 3.8416/200)/(1+3.8416/100) ~= 0.7889
    # lower ~= 0.7112, upper ~= 0.8667
    ci = wilson_confidence_interval(80, 100, 0.95)
    assert ci is not None
    assert ci.estimate == pytest.approx(0.80)
    assert ci.lower == pytest.approx(0.7112, abs=1e-3)
    assert ci.upper == pytest.approx(0.8667, abs=1e-3)
    assert wilson_confidence_interval(0, 0) is None


def test_slice_evaluation_gaps_support_and_error_contribution() -> None:
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        categorical_features=["grp"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
    )
    # Overall: 200 rows; grp=="A" has 100 rows (50% wrong -> acc=0.50, 50 errors),
    # grp=="B" has 100 rows (100% right -> acc=1.00, 0 errors).
    # Overall acc = 0.75, total errors = 50 -> grp=="A" accounts for 100% of errors!
    ref_df = pd.DataFrame(
        {
            "x": range(200),
            "grp": ["A"] * 100 + ["B"] * 100,
            "prob": ([0.9] * 50 + [0.1] * 50) * 2,
            "pred": ([1] * 50 + [0] * 50) * 2,
            "actual": ([1] * 50 + [0] * 50) * 2,
        }
    )
    cur_df = pd.DataFrame(
        {
            "x": range(200),
            "grp": ["A"] * 100 + ["B"] * 100,
            "prob": ([0.9] * 50 + [0.1] * 50) * 2,
            "pred": ([1] * 50 + [0] * 50) * 2,
            "actual": ([0] * 25 + [1] * 25 + [1] * 25 + [0] * 25) + ([1] * 50 + [0] * 50),
        }
    )
    s_a = SliceDefinition(
        slice_id="s_a",
        name="grp == 'A'",
        feature_names=["grp"],
        conditions=[SliceCondition(feature_name="grp", operator=SliceOperator.EQ, value="A")],
    )
    ev = evaluate_slice(
        s_a,
        ref_df,
        cur_df,
        contract,
        SliceConfig(min_slice_records=50, min_labeled_slice_records=50, min_class_observations=10),
        MonitoringConfig(),
        overall_cur_accuracy=0.75,
        total_cur_errors=50,
    )
    assert ev.support_status == SliceSupportStatus.SUPPORTED
    assert ev.current_performance is not None
    assert ev.current_performance.accuracy == pytest.approx(0.50)
    assert ev.overall_accuracy_gap == pytest.approx(-0.25)
    assert ev.complement_accuracy_gap == pytest.approx(-0.50)
    assert ev.error_contribution_share == pytest.approx(1.0)
    assert ev.population_shift.reference_share == pytest.approx(0.50)
    assert ev.population_shift.current_share == pytest.approx(0.50)
