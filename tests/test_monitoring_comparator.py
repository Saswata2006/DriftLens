"""Tests for reference-vs-current performance comparison."""

from __future__ import annotations

import pytest
from backend.app.schemas.monitoring import (
    CalibrationResult,
    DegradationStatus,
    MetricStatus,
    MonitoringConfig,
    PerformanceMetricsResult,
)
from backend.engines.monitoring.comparator import compare_performance


def _perf(
    *,
    acc: float = 0.90,
    brier: float = 0.10,
    roc_auc: float = 0.90,
    cov: float = 100.0,
) -> PerformanceMetricsResult:
    return PerformanceMetricsResult(
        status=MetricStatus.AVAILABLE,
        total_count=100,
        eligible_count=100,
        label_coverage_pct=cov,
        accuracy=acc,
        balanced_accuracy=acc,
        precision=acc,
        recall=acc,
        specificity=acc,
        f1_score=acc,
        mcc=0.80,
        roc_auc=roc_auc,
        average_precision=0.90,
        brier_score=brier,
        log_loss=0.30,
    )


def _cal(*, ece: float = 0.02) -> CalibrationResult:
    return CalibrationResult(
        status=MetricStatus.AVAILABLE,
        eligible_count=100,
        num_bins=10,
        ece=ece,
        mce=ece * 2,
    )


def test_degradation_directions_zero_ref_and_coverage_warnings() -> None:
    # Accuracy drops by -0.10 (degraded), Brier rises by +0.08 (degraded),
    # ECE drops from 0.0 -> 0.05 (degraded, relative_change must be None!)
    ref_p = _perf(acc=0.90, brier=0.10, cov=100.0)
    cur_p = _perf(acc=0.80, brier=0.18, cov=35.0)
    ref_c = _cal(ece=0.0)
    cur_c = _cal(ece=0.05)

    comp = compare_performance(ref_p, cur_p, ref_c, cur_c, MonitoringConfig())
    by_name = {c.metric_name: c for c in comp.comparisons}

    assert by_name["accuracy"].degradation_status == DegradationStatus.DEGRADED
    assert by_name["accuracy"].absolute_change == pytest.approx(-0.10)
    assert by_name["brier_score"].degradation_status == DegradationStatus.DEGRADED
    assert by_name["brier_score"].expected_direction == "lower_is_better"
    assert by_name["ece"].degradation_status == DegradationStatus.DEGRADED
    assert by_name["ece"].relative_change is None
    assert len(comp.comparability_warnings) >= 2


def test_signed_and_near_zero_relative_changes_omitted() -> None:
    ref = _perf()
    cur = _perf()
    ref.mcc = -0.2
    cur.mcc = -0.4
    ref.brier_score = 1e-8
    cur.brier_score = 0.02
    comparison = compare_performance(ref, cur, None, None, MonitoringConfig())
    by_name = {item.metric_name: item for item in comparison.comparisons}
    assert by_name["mcc"].absolute_change == pytest.approx(-0.2)
    assert by_name["mcc"].relative_change is None
    assert by_name["brier_score"].relative_change is None
