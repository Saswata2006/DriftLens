"""Tests for alert generation rules, sparse-bin MCE guard, capping, and status precedence."""

from __future__ import annotations

import numpy as np
import pytest
from backend.app.schemas.alerts import (
    AlertConfig,
    AlertSeverity,
    AlertType,
    OverallMonitoringStatus,
)
from backend.app.schemas.data_contract import MonitoringMode
from backend.app.schemas.drift import DatasetDriftReport, DriftConfig, DriftStatus
from backend.app.schemas.monitoring import (
    CalibrationBin,
    CalibrationResult,
    ConfusionMatrixResult,
    DegradationStatus,
    MetricComparison,
    MetricStatus,
    ModelMonitoringReport,
    MonitoringCapability,
    MonitoringConfig,
    PerformanceComparisonSummary,
    SilentFailureSummary,
)
from backend.app.schemas.quality import DataQualityReport, IssueSeverity, ValidationIssue
from backend.app.schemas.slices import (
    PerformanceMetricsResult,
    SliceAnalysisReport,
    SliceCondition,
    SliceConfig,
    SliceDefinition,
    SliceEvaluationResult,
    SliceOperator,
    SlicePopulationShift,
    SliceRankingCriterion,
    SliceSupportStatus,
)
from backend.engines.alerts import AlertEngine, determine_overall_status
from backend.engines.alerts.rules import evaluate_model_monitoring_alerts


def _ok_quality() -> DataQualityReport:
    return DataQualityReport(
        dataset_role="current",
        is_valid=True,
        row_count=100,
        column_count=3,
        column_names=["x", "prob", "pred"],
        detected_types={"x": "float64", "prob": "float64", "pred": "int64"},
        missing_values={},
        missing_value_percentages={},
        duplicate_row_count=0,
    )


def _cap(*, labeled: bool = True) -> MonitoringCapability:
    return MonitoringCapability(
        mode=MonitoringMode.FULL,
        can_monitor_features=True,
        can_monitor_predictions=True,
        can_monitor_probabilities=True,
        can_monitor_confidence=True,
        reference_labeled=True,
        current_labeled=labeled,
        can_evaluate_reference_performance=True,
        can_evaluate_current_performance=labeled,
        can_compare_performance=labeled,
    )


def test_sparse_bin_mce_never_triggers_critical_alert() -> None:
    q = _ok_quality()
    sparse_cal = CalibrationResult(
        status=MetricStatus.AVAILABLE,
        eligible_count=100,
        num_bins=2,
        ece=0.01,
        mce=0.50,
        bins=[
            CalibrationBin(
                bin_index=0,
                lower_bound=0.0,
                upper_bound=0.5,
                count=95,
                mean_predicted_probability=0.2,
                observed_positive_frequency=0.2,
                absolute_gap=0.0,
            ),
            CalibrationBin(
                bin_index=1,
                lower_bound=0.5,
                upper_bound=1.0,
                count=5,  # sparse (< 30)
                mean_predicted_probability=0.9,
                observed_positive_frequency=0.4,
                absolute_gap=0.5,
            ),
        ],
    )
    mm = ModelMonitoringReport(
        validation_passed=True,
        capability=_cap(labeled=True),
        current_calibration=sparse_cal,
        performance_comparison=PerformanceComparisonSummary(
            status=MetricStatus.AVAILABLE,
            reference_eligible_count=100,
            current_eligible_count=100,
            reference_coverage_pct=100.0,
            current_coverage_pct=100.0,
            comparisons=[
                MetricComparison(
                    metric_name="mce",
                    reference_value=0.05,
                    current_value=0.50,
                    absolute_change=0.45,
                    relative_change=9.0,
                    expected_direction="lower_is_better",
                    degradation_status=DegradationStatus.DEGRADED,
                    tolerance=0.05,
                )
            ],
        ),
        config=MonitoringConfig(),
    )
    summary = AlertEngine().evaluate(
        ref_quality=q,
        cur_quality=q,
        input_drift=None,
        model_monitoring=mm,
        slice_analysis=None,
        slice_config=SliceConfig(),
        alert_config=AlertConfig(sparse_bin_min_count=30),
    )
    cal_alerts = [a for a in summary.alerts if a.alert_type == AlertType.CALIBRATION]
    assert len(cal_alerts) == 1
    assert cal_alerts[0].severity == AlertSeverity.INFO


def test_slice_alert_capping_and_invalid_input_precedence() -> None:
    bad_q = _ok_quality().model_copy(
        update={
            "is_valid": False,
            "blocking_errors": [
                ValidationIssue(
                    code="INVALID_PROBABILITIES",
                    severity=IssueSeverity.BLOCKING,
                    message="Prob > 1",
                )
            ],
        }
    )
    mm_bad = ModelMonitoringReport(
        validation_passed=False,
        capability=_cap(labeled=False),
        config=MonitoringConfig(),
    )
    summary_bad = AlertEngine().evaluate(
        ref_quality=_ok_quality(),
        cur_quality=bad_q,
        input_drift=None,
        model_monitoring=mm_bad,
        slice_analysis=None,
        slice_config=SliceConfig(),
    )
    status, _ = determine_overall_status(
        ref_quality=_ok_quality(),
        cur_quality=bad_q,
        input_drift=None,
        model_monitoring=mm_bad,
        alerts=summary_bad.alerts,
        alert_config=AlertConfig(),
    )
    assert status == OverallMonitoringStatus.INVALID_INPUT

    # Slice alert capping
    evals = [
        SliceEvaluationResult(
            slice_def=SliceDefinition(
                slice_id=f"s_{i}",
                name=f"slice_{i}",
                feature_names=["x"],
                conditions=[SliceCondition(feature_name="x", operator=SliceOperator.EQ, value=i)],
            ),
            support_status=SliceSupportStatus.SUPPORTED,
            reference_total_records=100,
            current_total_records=100,
            reference_labeled_records=100,
            current_labeled_records=100,
            reference_label_coverage_pct=100.0,
            current_label_coverage_pct=100.0,
            population_shift=SlicePopulationShift(
                reference_share=0.1, current_share=0.1, share_diff_pp=0.0
            ),
            current_performance=PerformanceMetricsResult(
                status=MetricStatus.AVAILABLE,
                total_count=100,
                eligible_count=100,
                label_coverage_pct=100.0,
                accuracy=0.50,
            ),
            reference_overall_accuracy_gap=0.0,
            reference_confusion_matrix=ConfusionMatrixResult(
                labels=[0, 1],
                eligible_count=100,
                tn=40,
                fp=10,
                fn=10,
                tp=40,
                raw_matrix=[[40, 10], [10, 40]],
                normalized_matrix=[[0.8, 0.2], [0.2, 0.8]],
            ),
            current_confusion_matrix=ConfusionMatrixResult(
                labels=[0, 1],
                eligible_count=100,
                tn=25,
                fp=25,
                fn=25,
                tp=25,
                raw_matrix=[[25, 25], [25, 25]],
                normalized_matrix=[[0.5, 0.5], [0.5, 0.5]],
            ),
            overall_accuracy_gap=-0.20,
        )
        for i in range(5)
    ]
    sa = SliceAnalysisReport(
        validation_passed=True,
        total_discovered_slices=5,
        evaluated_slices_count=5,
        supported_slices_count=5,
        insufficient_support_count=0,
        ranking_criterion=SliceRankingCriterion.LOWEST_ACCURACY,
        all_evaluations=evals,
        config=SliceConfig(),
    )
    mm_ok = ModelMonitoringReport(
        validation_passed=True, capability=_cap(labeled=True), config=MonitoringConfig()
    )
    capped = AlertEngine().evaluate(
        ref_quality=_ok_quality(),
        cur_quality=_ok_quality(),
        input_drift=DatasetDriftReport(
            total_features=1,
            evaluated_features=1,
            drifted_features=0,
            stable_features=1,
            moderate_drift_count=0,
            significant_drift_count=0,
            insufficient_data_count=0,
            unavailable_features=0,
            drift_share=0.0,
            evaluation_coverage=1.0,
            dataset_status=DriftStatus.STABLE,
            reference_quality_valid=True,
            current_quality_valid=True,
            config=DriftConfig(),
        ),
        model_monitoring=mm_ok,
        slice_analysis=sa,
        slice_config=SliceConfig(),
        alert_config=AlertConfig(max_slice_alerts=2),
    )
    assert capped.slice_alerts_truncated is True
    assert capped.total_slice_alerts_before_cap == 5
    assert capped.counts_by_severity["high"] == 5
    assert len(capped.alerts) == 2
    assert capped.total_alerts == 5
    status, _ = determine_overall_status(
        ref_quality=_ok_quality(),
        cur_quality=_ok_quality(),
        input_drift=None,
        model_monitoring=mm_ok,
        alerts=capped.alerts,
        alert_config=AlertConfig(),
        full_counts_by_severity=capped.counts_by_severity,
    )
    assert status == OverallMonitoringStatus.ACTION_REQUIRED


@pytest.mark.parametrize(
    ("rate,support,expected"),
    [
        (np.nextafter(0.15, 0.0), 20, None),
        (0.15, 20, AlertSeverity.HIGH),
        (np.nextafter(0.30, 0.0), 20, AlertSeverity.HIGH),
        (0.30, 20, AlertSeverity.CRITICAL),
        (0.30, 19, None),
    ],
)
def test_high_confidence_alert_threshold_boundaries(
    rate: float, support: int, expected: AlertSeverity | None
) -> None:
    monitor = ModelMonitoringReport(
        validation_passed=True,
        capability=_cap(),
        config=MonitoringConfig(),
        current_silent_failures=SilentFailureSummary(
            status=MetricStatus.AVAILABLE,
            confidence_threshold=0.9,
            total_records=100,
            labeled_eligible_records=100,
            high_confidence_labeled_records=support,
            high_confidence_incorrect_count=int(rate * support),
            high_confidence_error_rate=rate,
        ),
    )
    alerts = [
        a
        for a in evaluate_model_monitoring_alerts(monitor, AlertConfig())
        if a.metric_name == "high_confidence_error_rate"
    ]
    assert (alerts[0].severity if alerts else None) == expected
