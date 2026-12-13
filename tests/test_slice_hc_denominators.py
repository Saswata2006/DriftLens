"""Controlled denominators and support gates for high-confidence slice monitoring."""

from __future__ import annotations

import pandas as pd
import pytest
from backend.app.schemas.alerts import AlertConfig, AlertSeverity
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import (
    MetricStatus,
    ModelMonitoringReport,
    MonitoringCapability,
    MonitoringConfig,
)
from backend.app.schemas.slices import (
    SliceCondition,
    SliceConfig,
    SliceDefinition,
    SliceOperator,
    SliceRankingCriterion,
)
from backend.engines.alerts.rules import evaluate_model_monitoring_alerts
from backend.engines.monitoring.silent_failures import detect_silent_failures
from backend.engines.slicing.evaluator import evaluate_slice
from backend.engines.slicing.ranking import rank_slices

CONTRACT = DataContract(
    monitoring_mode=MonitoringMode.FULL,
    numerical_features=["x"],
    categorical_features=["group"],
    record_id_column="record_id",
    prediction_column="pred",
    probability_column="prob",
    ground_truth_column="actual",
)
SLICE = SliceDefinition(
    slice_id="target",
    name="target",
    feature_names=["group"],
    conditions=[SliceCondition(feature_name="group", operator=SliceOperator.EQ, value="target")],
)
MONITOR_CONFIG = MonitoringConfig(high_confidence_threshold=0.9)


def _row(pred: int, actual: int | None, *, high: bool) -> dict[str, object]:
    return {
        "pred": pred,
        "actual": actual,
        "prob": (0.95 if high else 0.6) if pred == 1 else (0.05 if high else 0.4),
    }


def _frame(rows: list[dict[str, object]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"record_id": f"row-{i}", "x": float(i), "group": "target", **row}
            for i, row in enumerate(rows)
        ]
    )


def _evaluation(df: pd.DataFrame, *, min_labeled: int = 5):
    config = SliceConfig(
        min_slice_records=5,
        min_labeled_slice_records=min_labeled,
        min_class_observations=1,
    )
    result = evaluate_slice(SLICE, df, df, CONTRACT, config, MONITOR_CONFIG)
    return result, config


def _hc_alerts(summary):
    capability = MonitoringCapability(
        mode=MonitoringMode.FULL,
        can_monitor_features=True,
        can_monitor_predictions=True,
        can_monitor_probabilities=True,
        can_monitor_confidence=True,
        reference_labeled=True,
        current_labeled=True,
        can_evaluate_reference_performance=True,
        can_evaluate_current_performance=True,
        can_compare_performance=True,
    )
    report = ModelMonitoringReport(
        validation_passed=True,
        capability=capability,
        config=MONITOR_CONFIG,
        current_silent_failures=summary,
    )
    return [
        alert
        for alert in evaluate_model_monitoring_alerts(report, AlertConfig())
        if alert.metric_name == "high_confidence_error_rate"
    ]


def test_controlled_40_record_slice_denominators() -> None:
    # 12 correct HC, 3 HC false positives, 5 HC false negatives,
    # 10 labeled low-confidence, and 10 unlabeled HC predictions.
    rows = (
        [_row(1, 1, high=True) for _ in range(6)]
        + [_row(0, 0, high=True) for _ in range(6)]
        + [_row(1, 0, high=True) for _ in range(3)]
        + [_row(0, 1, high=True) for _ in range(5)]
        + [_row(i % 2, i % 2, high=False) for i in range(10)]
        + [_row(i % 2, None, high=True) for i in range(10)]
    )
    df = _frame(rows)
    original = df.copy(deep=True)
    result, config = _evaluation(df)
    summary = result.current_silent_failures
    assert summary is not None
    assert result.current_total_records == summary.total_records == 40
    assert result.current_labeled_records == summary.labeled_eligible_records == 30
    assert summary.high_confidence_labeled_records == 20
    assert summary.high_confidence_incorrect_count == 8
    assert summary.high_confidence_error_rate == pytest.approx(8 / 20)
    assert summary.high_confidence_coverage == pytest.approx(20 / 30)
    assert summary.false_positive_count == 3
    assert summary.false_negative_count == 5
    assert (
        len(rank_slices([result], config, criterion=SliceRankingCriterion.HIGHEST_HC_ERROR_RATE))
        == 1
    )
    assert _hc_alerts(summary)[0].severity == AlertSeverity.CRITICAL
    pd.testing.assert_frame_equal(df, original)


@pytest.mark.parametrize(
    ("case,rows,expected_labeled,expected_hc,expected_rate,expected_coverage,expected_status"),
    [
        (
            "zero_hc",
            [_row(i % 2, i % 2, high=False) for i in range(30)],
            30,
            0,
            None,
            0.0,
            MetricStatus.PARTIAL,
        ),
        (
            "unlabeled",
            [_row(i % 2, None, high=True) for i in range(40)],
            0,
            0,
            None,
            None,
            MetricStatus.UNAVAILABLE,
        ),
        (
            "partially_labeled",
            [_row(1, 0, high=True) for _ in range(8)]
            + [_row(0, 0, high=True) for _ in range(12)]
            + [_row(1, None, high=True) for _ in range(10)],
            20,
            20,
            8 / 20,
            1.0,
            MetricStatus.AVAILABLE,
        ),
    ],
)
def test_unavailable_and_partial_denominators(
    case: str,
    rows: list[dict[str, object]],
    expected_labeled: int,
    expected_hc: int,
    expected_rate: float | None,
    expected_coverage: float | None,
    expected_status: MetricStatus,
) -> None:
    df = _frame(rows)
    summary = detect_silent_failures(df, CONTRACT, MONITOR_CONFIG)
    assert summary.status == expected_status, case
    assert summary.labeled_eligible_records == expected_labeled
    assert summary.high_confidence_labeled_records == expected_hc
    assert summary.high_confidence_error_rate == expected_rate
    assert summary.high_confidence_coverage == expected_coverage
    if expected_rate is None:
        assert not _hc_alerts(summary)


@pytest.mark.parametrize("hc_count,eligible", [(19, False), (20, True), (21, True)])
def test_high_confidence_support_boundary_controls_ranking_and_alerts(
    hc_count: int, eligible: bool
) -> None:
    # All HC observations are confirmed errors; the remaining labeled rows are
    # low-confidence and correct. Thirty labeled rows provide independent slice support.
    rows = (
        [_row(1 if i % 2 else 0, 0 if i % 2 else 1, high=True) for i in range(hc_count)]
        + [_row(i % 2, i % 2, high=False) for i in range(30 - hc_count)]
        + [_row(i % 2, None, high=True) for i in range(10)]
    )
    result, config = _evaluation(_frame(rows), min_labeled=20)
    summary = result.current_silent_failures
    assert summary is not None
    assert summary.labeled_eligible_records == 30
    assert summary.high_confidence_labeled_records == hc_count
    assert summary.high_confidence_incorrect_count == hc_count
    assert summary.high_confidence_error_rate == 1.0
    assert summary.high_confidence_coverage == pytest.approx(hc_count / 30)
    ranked = rank_slices([result], config, criterion=SliceRankingCriterion.HIGHEST_HC_ERROR_RATE)
    assert bool(ranked) is eligible
    if eligible:
        assert ranked[0].score == 1.0
    alerts = _hc_alerts(summary)
    assert bool(alerts) is eligible
    if eligible:
        assert alerts[0].severity == AlertSeverity.CRITICAL
        assert alerts[0].sample_support == hc_count
