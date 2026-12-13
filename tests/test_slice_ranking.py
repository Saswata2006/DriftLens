"""Tests for deterministic slice ranking and exclusion of unsupported slices."""

from __future__ import annotations

import pytest
from backend.app.schemas.monitoring import (
    ConfusionMatrixResult,
    MetricStatus,
    PerformanceMetricsResult,
    SilentFailureSummary,
)
from backend.app.schemas.slices import (
    SliceCondition,
    SliceConfig,
    SliceDefinition,
    SliceEvaluationResult,
    SliceOperator,
    SlicePopulationShift,
    SliceRankingCriterion,
    SliceSupportStatus,
)
from backend.engines.slicing.ranking import rank_slices


def _ev(
    sid: str,
    acc: float,
    n: int,
    status: SliceSupportStatus = SliceSupportStatus.SUPPORTED,
) -> SliceEvaluationResult:
    return SliceEvaluationResult(
        slice_def=SliceDefinition(
            slice_id=sid,
            name=sid,
            feature_names=["f"],
            conditions=[SliceCondition(feature_name="f", operator=SliceOperator.EQ, value=sid)],
        ),
        support_status=status,
        reference_total_records=n,
        current_total_records=n,
        reference_labeled_records=n,
        current_labeled_records=n,
        reference_label_coverage_pct=100.0,
        current_label_coverage_pct=100.0,
        population_shift=SlicePopulationShift(
            reference_share=0.1, current_share=0.1, share_diff_pp=0.0
        ),
        current_performance=PerformanceMetricsResult(
            status=MetricStatus.AVAILABLE,
            total_count=n,
            eligible_count=n,
            label_coverage_pct=100.0,
            accuracy=acc,
        ),
    )


def test_unsupported_slices_excluded_and_tie_breaking_deterministic() -> None:
    evals = [
        _ev("tiny_bad", acc=0.10, n=10, status=SliceSupportStatus.INSUFFICIENT_CURRENT_SUPPORT),
        _ev("slice_b", acc=0.60, n=100),
        _ev("slice_a", acc=0.60, n=150),  # same accuracy, larger support -> ranks first
        _ev("slice_c", acc=0.85, n=200),
    ]
    ranked = rank_slices(
        evals,
        SliceConfig(),
        criterion=SliceRankingCriterion.LOWEST_ACCURACY,
    )
    assert [r.slice_id for r in ranked] == ["slice_a", "slice_b", "slice_c"]
    assert "tiny_bad" not in [r.slice_id for r in ranked]


@pytest.mark.parametrize("criterion", list(SliceRankingCriterion))
def test_all_eight_ranking_directions(criterion: SliceRankingCriterion) -> None:
    evaluations = [_ev("a", 0.2, 100), _ev("b", 0.5, 100), _ev("c", 0.8, 100)]
    for idx, ev in enumerate(evaluations):
        ev.current_performance.f1_score = [0.2, 0.5, 0.8][idx]
        ev.reference_performance = PerformanceMetricsResult(
            status=MetricStatus.AVAILABLE,
            total_count=100,
            eligible_count=100,
            label_coverage_pct=100,
            accuracy=0.9,
            f1_score=0.9,
        )
        ev.overall_accuracy_gap = [-0.6, -0.3, 0.0][idx]
        ev.complement_accuracy_gap = [-0.7, -0.2, 0.1][idx]
        ev.error_contribution_share = [0.6, 0.3, 0.1][idx]
        ev.current_silent_failures = SilentFailureSummary(
            status=MetricStatus.AVAILABLE,
            confidence_threshold=0.9,
            total_records=100,
            labeled_eligible_records=100,
            high_confidence_labeled_records=60,
            high_confidence_incorrect_count=0,
            high_confidence_error_rate=[0.6, 0.3, 0.1][idx],
        )
        ev.current_confusion_matrix = ConfusionMatrixResult(
            labels=[0, 1],
            eligible_count=100,
            tn=40,
            fp=10,
            fn=10,
            tp=40,
            raw_matrix=[[40, 10], [10, 40]],
            normalized_matrix=[[0.8, 0.2], [0.2, 0.8]],
        )
    ranked = rank_slices(evaluations, SliceConfig(), criterion=criterion)
    assert [item.slice_id for item in ranked] == ["a", "b", "c"]


def test_current_only_accuracy_survives_missing_reference_support() -> None:
    ev = _ev("new_segment", 0.2, 100, SliceSupportStatus.INSUFFICIENT_REFERENCE_SUPPORT)
    ev.reference_total_records = 0
    ev.reference_labeled_records = 0
    assert [
        item.slice_id
        for item in rank_slices(
            [ev], SliceConfig(), criterion=SliceRankingCriterion.LOWEST_ACCURACY
        )
    ] == ["new_segment"]
    assert (
        rank_slices([ev], SliceConfig(), criterion=SliceRankingCriterion.LARGEST_ACCURACY_DROP)
        == []
    )
