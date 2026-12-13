"""Independent Day 4 reliability boundaries."""

from __future__ import annotations

import math

import pandas as pd
import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import MonitoringConfig
from backend.app.schemas.slices import SliceCondition, SliceConfig, SliceDefinition, SliceOperator
from backend.engines.orchestration import UnifiedMonitor
from backend.engines.slicing.analyzer import SliceDebugger
from backend.engines.slicing.evaluator import evaluate_slice, wilson_confidence_interval
from ml.drift_simulator import get_loan_default_contract


@pytest.mark.parametrize("successes,n", [(0, 10), (10, 10), (5, 10), (500, 1000)])
def test_wilson_formula(successes: int, n: int) -> None:
    interval = wilson_confidence_interval(successes, n)
    assert interval is not None
    z = 1.959963984540054
    p = successes / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    half = z / denominator * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    assert interval.lower == pytest.approx(max(0, center - half), abs=1e-12)
    assert interval.upper == pytest.approx(min(1, center + half), abs=1e-12)
    assert 0 <= interval.lower <= interval.upper <= 1


def test_wilson_zero_and_invalid_confidence() -> None:
    assert wilson_confidence_interval(0, 0) is None
    with pytest.raises(ValueError, match="confidence_level"):
        wilson_confidence_interval(2, 4, 1.0)


def test_controlled_healthy_fixture() -> None:
    n = 200
    ref = pd.DataFrame(
        {
            "record_id": [f"R{i}" for i in range(n)],
            "age": [30, 40] * 100,
            "income": [40000.0, 70000.0] * 100,
            "loan_amount": [10000.0, 20000.0] * 100,
            "credit_score": [650, 750] * 100,
            "employment_years": [3.0, 8.0] * 100,
            "debt_to_income": [0.2, 0.4] * 100,
            "employment_type": ["full_time", "part_time"] * 100,
            "loan_purpose": ["auto", "education"] * 100,
            "timestamp": ["2026-01-01"] * n,
            "probability": [0.1, 0.9] * 100,
            "prediction": [0, 1] * 100,
            "actual": [0, 1] * 100,
        }
    )
    cur = ref.copy()
    cur["record_id"] = [f"C{i}" for i in range(n)]
    report = UnifiedMonitor().run(
        ref,
        cur,
        get_loan_default_contract(),
        slice_config=SliceConfig(enable_within_slice_drift=False),
    )
    assert report.overall_status.value == "healthy"
    assert report.alert_summary.counts_by_severity["high"] == 0
    assert report.alert_summary.counts_by_severity["warning"] == 0
    assert report.model_monitoring.current_performance.accuracy == 1.0


@pytest.mark.parametrize(
    "enabled,budget,expected", [(False, 5, 0), (True, 0, 0), (True, 1, 1), (True, 10, 4)]
)
def test_within_slice_detector_call_budget(
    monkeypatch: pytest.MonkeyPatch, enabled: bool, budget: int, expected: int
) -> None:
    from backend.engines.drift.detector import DriftDetector

    calls: list[list[str]] = []

    def fake_detect(
        self: DriftDetector,
        reference_df: pd.DataFrame,
        current_df: pd.DataFrame,
        contract: DataContract,
        **kwargs: object,
    ) -> object:
        calls.append(contract.feature_columns)
        return type(
            "Result",
            (),
            {
                "dataset_status": type("S", (), {"value": "stable"})(),
                "evaluated_features": 1,
                "drifted_features": 0,
                "feature_results": [],
            },
        )()

    monkeypatch.setattr(DriftDetector, "detect", fake_detect)
    n = 100
    df = pd.DataFrame(
        {
            "x": list(range(n)),
            "y": list(range(n)),
            "p": [0.1, 0.9] * 50,
            "pred": [0, 1] * 50,
            "actual": [0, 1] * 50,
        }
    )
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x", "y"],
        probability_column="p",
        prediction_column="pred",
        ground_truth_column="actual",
    )
    report = SliceDebugger().analyze(
        df,
        df,
        contract,
        slice_config=SliceConfig(
            enable_within_slice_drift=enabled,
            max_within_slice_drift_analyses=budget,
            min_slice_records=5,
            min_labeled_slice_records=5,
            min_class_observations=1,
            numerical_quantile_bins=2,
        ),
    )
    assert len(calls) == expected
    assert all(len(features) == 1 for features in calls)
    assert report.evaluated_slices_count == 4


@pytest.mark.parametrize(
    "count,expected", [(49, "insufficient_current_support"), (50, "supported"), (51, "supported")]
)
def test_slice_record_support_boundary(count: int, expected: str) -> None:
    def frame(n: int) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "segment": ["target"] * n + ["other"] * (100 - n),
                "x": range(100),
                "p": [0.1, 0.9] * 50,
                "pred": [0, 1] * 50,
                "actual": [0, 1] * 50,
            }
        )

    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        categorical_features=["segment"],
        probability_column="p",
        prediction_column="pred",
        ground_truth_column="actual",
    )
    definition = SliceDefinition(
        slice_id="target",
        name="target",
        feature_names=["segment"],
        conditions=[
            SliceCondition(feature_name="segment", operator=SliceOperator.EQ, value="target")
        ],
    )
    result = evaluate_slice(
        definition, frame(60), frame(count), contract, SliceConfig(), MonitoringConfig()
    )
    assert result.support_status.value == expected


@pytest.mark.parametrize(
    "labeled,expected", [(49, "insufficient_ground_truth"), (50, "supported"), (51, "supported")]
)
def test_slice_labeled_support_boundary(labeled: int, expected: str) -> None:
    df = pd.DataFrame(
        {
            "segment": ["target"] * 60 + ["other"] * 40,
            "x": range(100),
            "p": [0.1, 0.9] * 50,
            "pred": [0, 1] * 50,
            "actual": [0, 1] * 50,
        }
    )
    cur = df.copy()
    cur.loc[labeled:59, "actual"] = float("nan")
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        categorical_features=["segment"],
        probability_column="p",
        prediction_column="pred",
        ground_truth_column="actual",
    )
    definition = SliceDefinition(
        slice_id="target",
        name="target",
        feature_names=["segment"],
        conditions=[
            SliceCondition(feature_name="segment", operator=SliceOperator.EQ, value="target")
        ],
    )
    result = evaluate_slice(definition, df, cur, contract, SliceConfig(), MonitoringConfig())
    assert result.support_status.value == expected


@pytest.mark.parametrize(
    "positives,expected", [(9, "insufficient_class_support"), (10, "supported"), (11, "supported")]
)
def test_slice_class_support_boundary(positives: int, expected: str) -> None:
    truth = [1] * positives + [0] * (60 - positives) + [0, 1] * 20
    df = pd.DataFrame(
        {
            "segment": ["target"] * 60 + ["other"] * 40,
            "x": range(100),
            "p": [0.9 if y else 0.1 for y in truth],
            "pred": truth,
            "actual": truth,
        }
    )
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        categorical_features=["segment"],
        probability_column="p",
        prediction_column="pred",
        ground_truth_column="actual",
    )
    definition = SliceDefinition(
        slice_id="target",
        name="target",
        feature_names=["segment"],
        conditions=[
            SliceCondition(feature_name="segment", operator=SliceOperator.EQ, value="target")
        ],
    )
    result = evaluate_slice(definition, df, df, contract, SliceConfig(), MonitoringConfig())
    assert result.support_status.value == expected
