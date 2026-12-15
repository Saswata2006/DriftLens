"""Boundaries consumed directly by the Day 4 alert rules."""

from __future__ import annotations

import numpy as np
import pytest
from backend.app.schemas.alerts import AlertConfig, AlertSeverity
from backend.app.schemas.data_contract import MonitoringMode
from backend.app.schemas.drift import (
    DatasetDriftReport,
    DriftConfig,
    DriftSeverity,
    DriftStatus,
    FeatureDriftResult,
)
from backend.app.schemas.monitoring import (
    CalibrationBin,
    CalibrationResult,
    ConfusionMatrixResult,
    ContinuousOutputDriftResult,
    DegradationStatus,
    MetricComparison,
    MetricStatus,
    ModelMonitoringReport,
    MonitoringCapability,
    MonitoringConfig,
    PerformanceComparisonSummary,
    PerformanceMetricsResult,
    PredictionDriftResult,
)
from backend.app.schemas.quality import DataQualityReport, IssueSeverity, ValidationIssue
from backend.app.schemas.slices import (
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
from backend.engines.alerts import AlertEngine
from backend.engines.alerts.rules import (
    evaluate_data_quality_alerts,
    evaluate_input_drift_alerts,
    evaluate_model_monitoring_alerts,
    evaluate_slice_alerts,
)


def _quality() -> DataQualityReport:
    return DataQualityReport(
        is_valid=True,
        row_count=100,
        column_count=1,
        column_names=["x"],
        detected_types={"x": "float64"},
        missing_values={},
        missing_value_percentages={},
        duplicate_row_count=0,
    )


def _confusion(correct: int) -> ConfusionMatrixResult:
    tn = correct // 2
    tp = correct - tn
    fp = 50 - tn
    fn = 50 - tp
    return ConfusionMatrixResult(
        labels=[0, 1],
        eligible_count=100,
        tn=tn,
        fp=fp,
        fn=fn,
        tp=tp,
        raw_matrix=[[tn, fp], [fn, tp]],
        normalized_matrix=[[tn / 50, fp / 50], [fn / 50, tp / 50]],
    )


def _monitor(**updates) -> ModelMonitoringReport:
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
    updates.setdefault("reference_confusion_matrix", _confusion(80))
    updates.setdefault("current_confusion_matrix", _confusion(60))
    return ModelMonitoringReport(
        validation_passed=True, capability=capability, config=MonitoringConfig(), **updates
    )


def _comparison(*names: str) -> PerformanceComparisonSummary:
    return PerformanceComparisonSummary(
        status=MetricStatus.AVAILABLE,
        reference_eligible_count=100,
        current_eligible_count=100,
        reference_coverage_pct=100.0,
        current_coverage_pct=100.0,
        comparisons=[
            MetricComparison(
                metric_name=name,
                reference_value=0.8,
                current_value=0.6,
                absolute_change=-0.2,
                expected_direction="higher_is_better",
                degradation_status=DegradationStatus.DEGRADED,
                tolerance=0.1,
            )
            for name in names
        ],
    )


def _slice(index: int = 0, **updates) -> SliceEvaluationResult:
    definition = SliceDefinition(
        slice_id=f"slice-{index}",
        name=f"slice-{index}",
        feature_names=["group"],
        conditions=[SliceCondition(feature_name="group", operator=SliceOperator.EQ, value=index)],
    )
    values = dict(
        slice_def=definition,
        support_status=SliceSupportStatus.SUPPORTED,
        reference_total_records=100,
        current_total_records=100,
        reference_labeled_records=100,
        current_labeled_records=100,
        reference_label_coverage_pct=100.0,
        current_label_coverage_pct=100.0,
        population_shift=SlicePopulationShift(
            reference_share=0.5, current_share=0.5, share_diff_pp=0.0
        ),
        reference_performance=PerformanceMetricsResult(
            status=MetricStatus.AVAILABLE,
            total_count=100,
            eligible_count=100,
            label_coverage_pct=100.0,
            accuracy=0.8,
        ),
        current_performance=PerformanceMetricsResult(
            status=MetricStatus.AVAILABLE,
            total_count=100,
            eligible_count=100,
            label_coverage_pct=100.0,
            accuracy=0.8,
        ),
    )
    values.update(updates)
    return SliceEvaluationResult(**values)


def _analysis(evaluations: list[SliceEvaluationResult], config: SliceConfig) -> SliceAnalysisReport:
    return SliceAnalysisReport(
        validation_passed=True,
        total_discovered_slices=len(evaluations),
        evaluated_slices_count=len(evaluations),
        supported_slices_count=sum(
            ev.support_status == SliceSupportStatus.SUPPORTED for ev in evaluations
        ),
        insufficient_support_count=sum(
            ev.support_status != SliceSupportStatus.SUPPORTED for ev in evaluations
        ),
        ranking_criterion=SliceRankingCriterion.LOWEST_ACCURACY,
        all_evaluations=evaluations,
        config=config,
    )


def _slice_alerts(ev: SliceEvaluationResult, config: SliceConfig | None = None):
    config = config or SliceConfig()
    return evaluate_slice_alerts(_analysis([ev], config), config, AlertConfig())[0]


@pytest.mark.parametrize(
    ("coverage,expected"),
    [(np.nextafter(0.5, 0.0), True), (0.5, False), (np.nextafter(0.5, 1.0), False)],
    ids=["below", "equal", "above"],
)
def test_input_drift_evaluation_coverage_boundary(coverage: float, expected: bool) -> None:
    report = DatasetDriftReport(
        total_features=2,
        evaluated_features=1,
        drifted_features=0,
        stable_features=1,
        moderate_drift_count=0,
        significant_drift_count=0,
        insufficient_data_count=1,
        unavailable_features=0,
        drift_share=0.0,
        evaluation_coverage=coverage,
        dataset_status=DriftStatus.STABLE,
        reference_quality_valid=True,
        current_quality_valid=True,
        config=DriftConfig(),
    )
    alerts = evaluate_input_drift_alerts(report, AlertConfig())
    coverage_alerts = [a for a in alerts if a.metric_name == "evaluation_coverage"]
    assert bool(coverage_alerts) is expected
    if expected:
        assert coverage_alerts[0].severity == AlertSeverity.WARNING


@pytest.mark.parametrize(
    ("field,metric,threshold,expected_severity"),
    [
        ("error_contribution_share", "error_contribution_share", 0.25, AlertSeverity.WARNING),
        ("overall_accuracy_gap", "overall_accuracy_gap", 0.05, AlertSeverity.WARNING),
        ("complement_accuracy_gap", "complement_accuracy_gap", 0.05, AlertSeverity.WARNING),
        ("accuracy_drop", "accuracy_drop", 0.25, AlertSeverity.HIGH),
    ],
)
@pytest.mark.parametrize("position", ["below", "equal", "above"])
def test_slice_alert_numeric_boundaries(
    field: str, metric: str, threshold: float, expected_severity: AlertSeverity, position: str
) -> None:
    magnitude = {
        "below": np.nextafter(threshold, 0.0),
        "equal": threshold,
        "above": np.nextafter(threshold, 1.0),
    }[position]
    if field == "accuracy_drop":
        # Select observed accuracy around an exactly representable difference;
        # perturbing the difference itself would round during subtraction.
        current_accuracy = {
            "below": np.nextafter(0.25, 1.0),
            "equal": 0.25,
            "above": np.nextafter(0.25, 0.0),
        }[position]
        ev = _slice(
            reference_confusion_matrix=_confusion(50),
            current_confusion_matrix=_confusion(25),
            reference_performance=PerformanceMetricsResult(
                status=MetricStatus.AVAILABLE,
                total_count=100,
                eligible_count=100,
                label_coverage_pct=100.0,
                accuracy=0.5,
            ),
            current_performance=PerformanceMetricsResult(
                status=MetricStatus.AVAILABLE,
                total_count=100,
                eligible_count=100,
                label_coverage_pct=100.0,
                accuracy=current_accuracy,
            ),
        )
        config = SliceConfig(accuracy_degradation_threshold=0.25)
    elif field in ("overall_accuracy_gap", "complement_accuracy_gap"):
        ev = _slice(**{field: -magnitude})
    elif field == "error_contribution_share":
        ev = _slice(
            error_contribution_share=magnitude,
            population_shift=SlicePopulationShift(
                reference_share=0.1, current_share=0.1, share_diff_pp=0.0
            ),
        )
    else:
        ev = _slice(**{field: magnitude})
    alerts = [
        a
        for a in _slice_alerts(ev, config if field == "accuracy_drop" else None)
        if a.metric_name == metric
    ]
    assert bool(alerts) is (position != "below")
    if alerts:
        assert alerts[0].severity == expected_severity
        assert alerts[0].sample_support == 100


@pytest.mark.parametrize(
    ("magnitude,expected"),
    [
        (np.nextafter(0.10, 0.0), AlertSeverity.WARNING),
        (0.10, AlertSeverity.HIGH),
        (np.nextafter(0.10, 1.0), AlertSeverity.HIGH),
    ],
    ids=["below", "equal", "above"],
)
def test_overall_gap_high_escalation_boundary(magnitude: float, expected: AlertSeverity) -> None:
    alerts = [
        a
        for a in _slice_alerts(
            _slice(
                overall_accuracy_gap=-magnitude,
                reference_overall_accuracy_gap=0.0,
                reference_confusion_matrix=_confusion(80),
                current_confusion_matrix=_confusion(50),
            )
        )
        if a.metric_name == "overall_accuracy_gap"
    ]
    assert len(alerts) == 1
    assert alerts[0].severity == expected


@pytest.mark.parametrize("count,expected", [(9, False), (10, False), (11, True)])
def test_slice_alert_display_limit_boundary(count: int, expected: bool) -> None:
    config = SliceConfig()
    analysis = _analysis(
        [
            _slice(
                i,
                error_contribution_share=0.3,
                population_shift=SlicePopulationShift(
                    reference_share=0.1, current_share=0.1, share_diff_pp=0.0
                ),
            )
            for i in range(count)
        ],
        config,
    )
    summary = AlertEngine().evaluate(
        ref_quality=_quality(),
        cur_quality=_quality(),
        input_drift=None,
        model_monitoring=_monitor(),
        slice_analysis=analysis,
        slice_config=config,
        alert_config=AlertConfig(max_slice_alerts=10),
    )
    assert summary.slice_alerts_truncated is expected
    assert summary.total_slice_alerts_before_cap == count
    assert len([a for a in summary.alerts if a.metric_name == "error_contribution_share"]) == min(
        count, 10
    )
    assert summary.counts_by_severity["warning"] == count


@pytest.mark.parametrize(
    ("bin_count,expected"),
    [(29, AlertSeverity.INFO), (30, AlertSeverity.WARNING), (31, AlertSeverity.WARNING)],
)
def test_sparse_bin_mce_boundary(bin_count: int, expected: AlertSeverity) -> None:
    calibration = CalibrationResult(
        status=MetricStatus.AVAILABLE,
        eligible_count=100,
        num_bins=1,
        mce=0.4,
        bins=[CalibrationBin(bin_index=0, lower_bound=0.0, upper_bound=1.0, count=bin_count)],
    )
    comp = _comparison("mce")
    alerts = evaluate_model_monitoring_alerts(
        _monitor(current_calibration=calibration, performance_comparison=comp), AlertConfig()
    )
    matching = [a for a in alerts if a.metric_name == "mce"]
    assert len(matching) == 1
    assert matching[0].severity == expected
    assert bool(matching[0].warnings) is (bin_count < 30)


@pytest.mark.parametrize(
    ("spread,expected"),
    [(np.nextafter(25.0, 0.0), False), (25.0, True), (np.nextafter(25.0, 30.0), True)],
    ids=["below", "equal", "above"],
)
def test_slice_label_coverage_spread_boundary(spread: float, expected: bool) -> None:
    config = SliceConfig()
    analysis = _analysis(
        [_slice(1, current_label_coverage_pct=0.0), _slice(2, current_label_coverage_pct=spread)],
        config,
    )
    alerts, _, _ = evaluate_slice_alerts(analysis, config, AlertConfig())
    assert any(a.metric_name == "slice_label_coverage_spread" for a in alerts) is expected


@pytest.mark.parametrize(
    ("psi,expected"),
    [
        (np.nextafter(0.5, 0.0), AlertSeverity.WARNING),
        (0.5, AlertSeverity.HIGH),
        (np.nextafter(0.5, 1.0), AlertSeverity.HIGH),
    ],
    ids=["below", "equal", "above"],
)
def test_significant_feature_psi_alert_escalation(psi: float, expected: AlertSeverity) -> None:
    feature = FeatureDriftResult(
        feature_name="x",
        feature_type="numerical",
        reference_count=100,
        current_count=100,
        reference_missing_count=0,
        current_missing_count=0,
        reference_excluded_count=0,
        current_excluded_count=0,
        metrics={"psi": psi},
        status=DriftStatus.SIGNIFICANT_DRIFT,
        severity=DriftSeverity.HIGH,
        drift_detected=True,
    )
    drift = DatasetDriftReport(
        total_features=1,
        evaluated_features=1,
        drifted_features=1,
        stable_features=0,
        moderate_drift_count=0,
        significant_drift_count=1,
        insufficient_data_count=0,
        unavailable_features=0,
        drift_share=1.0,
        evaluation_coverage=1.0,
        dataset_status=DriftStatus.STABLE,
        reference_quality_valid=True,
        current_quality_valid=True,
        feature_results=[feature],
        config=DriftConfig(),
    )
    alerts = [
        a for a in evaluate_input_drift_alerts(drift, AlertConfig()) if a.metric_name == "psi"
    ]
    assert len(alerts) == 1
    assert alerts[0].severity == expected


@pytest.mark.parametrize(
    ("statuses,expected"),
    [
        ((DriftStatus.STABLE, DriftStatus.STABLE), []),
        ((DriftStatus.MODERATE_DRIFT, DriftStatus.STABLE), [AlertSeverity.WARNING]),
        ((DriftStatus.SIGNIFICANT_DRIFT, DriftStatus.STABLE), [AlertSeverity.HIGH]),
    ],
)
def test_dataset_drift_status_consumed_without_retesting_upstream_thresholds(
    statuses: tuple[DriftStatus, DriftStatus], expected: list[AlertSeverity]
) -> None:
    drift = DatasetDriftReport(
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
        dataset_status=statuses[0],
        reference_quality_valid=True,
        current_quality_valid=True,
        config=DriftConfig(),
    )
    alerts = [
        a
        for a in evaluate_input_drift_alerts(drift, AlertConfig())
        if a.metric_name == "drift_share"
    ]
    assert [a.severity for a in alerts] == expected


@pytest.mark.parametrize("flag", [False, True])
@pytest.mark.parametrize("output", ["prediction", "probability", "confidence"])
def test_output_drift_flag_consumption(output: str, flag: bool) -> None:
    if output == "prediction":
        result = PredictionDriftResult(
            status=MetricStatus.AVAILABLE,
            reference_count=100,
            current_count=100,
            reference_positive_rate=0.4,
            current_positive_rate=0.6,
            psi=0.3,
            drift_detected=flag,
        )
        report = _monitor(prediction_drift=result)
    else:
        result = ContinuousOutputDriftResult(
            output_name=output,
            status=MetricStatus.AVAILABLE,
            reference_count=100,
            current_count=100,
            psi=0.3,
            ks_statistic=0.2,
            drift_detected=flag,
        )
        report = _monitor(**{f"{output}_drift": result})
    alerts = [
        a
        for a in evaluate_model_monitoring_alerts(report, AlertConfig())
        if a.alert_type.value == "model_output_drift"
    ]
    assert bool(alerts) is flag
    if flag:
        assert alerts[0].severity == AlertSeverity.WARNING


@pytest.mark.parametrize(
    ("metrics,expected"),
    [
        ((), []),
        (("accuracy",), [AlertSeverity.HIGH]),
        (("f1_score",), [AlertSeverity.HIGH]),
        (("precision",), [AlertSeverity.WARNING]),
        (
            ("accuracy", "precision"),
            [AlertSeverity.HIGH, AlertSeverity.HIGH, AlertSeverity.WARNING],
        ),
    ],
)
def test_degraded_metric_count_and_severity_flags(
    metrics: tuple[str, ...], expected: list[AlertSeverity]
) -> None:
    alerts = evaluate_model_monitoring_alerts(
        _monitor(performance_comparison=_comparison(*metrics)), AlertConfig()
    )
    perf = [a for a in alerts if a.metric_name in (*metrics, "degraded_metric_count")]
    assert (
        sorted(
            (a.severity for a in perf),
            key=lambda s: -["info", "warning", "high", "critical"].index(s.value),
        )
        == expected
    )


@pytest.mark.parametrize(
    ("status,accuracy,gap,contribution,expected_metrics"),
    [
        (SliceSupportStatus.INSUFFICIENT_CURRENT_SUPPORT, 0.5, -0.2, 0.5, set()),
        (SliceSupportStatus.INSUFFICIENT_GROUND_TRUTH, 0.5, -0.2, 0.5, set()),
        (SliceSupportStatus.SUPPORTED, None, -0.2, None, set()),
        (SliceSupportStatus.SUPPORTED, 0.5, None, None, set()),
        (
            SliceSupportStatus.SUPPORTED,
            0.5,
            -0.2,
            0.5,
            {"overall_accuracy_gap", "error_contribution_share"},
        ),
    ],
)
def test_slice_alerts_require_supported_and_available_evidence(
    status: SliceSupportStatus,
    accuracy: float | None,
    gap: float | None,
    contribution: float | None,
    expected_metrics: set[str],
) -> None:
    performance = PerformanceMetricsResult(
        status=MetricStatus.AVAILABLE if accuracy is not None else MetricStatus.UNAVAILABLE,
        total_count=100,
        eligible_count=100 if accuracy is not None else 0,
        label_coverage_pct=100.0 if accuracy is not None else 0.0,
        accuracy=accuracy,
    )
    ev = _slice(
        support_status=status,
        reference_performance=PerformanceMetricsResult(
            status=MetricStatus.AVAILABLE,
            total_count=100,
            eligible_count=100,
            label_coverage_pct=100.0,
            accuracy=0.5,
        ),
        current_performance=performance,
        overall_accuracy_gap=gap,
        error_contribution_share=contribution,
        population_shift=SlicePopulationShift(
            reference_share=0.1, current_share=0.1, share_diff_pp=0.0
        ),
    )
    assert {a.metric_name for a in _slice_alerts(ev)} == expected_metrics


def test_error_contribution_requires_excess_over_population_share() -> None:
    ev = _slice(error_contribution_share=0.50)
    assert all(a.metric_name != "error_contribution_share" for a in _slice_alerts(ev))


def test_error_contribution_uses_labeled_population_share_when_available() -> None:
    ev = _slice(
        error_contribution_share=0.30,
        current_labeled_population_share=0.25,
        population_shift=SlicePopulationShift(
            reference_share=0.1, current_share=0.1, share_diff_pp=0.0
        ),
    )
    assert all(a.metric_name != "error_contribution_share" for a in _slice_alerts(ev))
    ev.current_labeled_population_share = 0.15
    assert any(a.metric_name == "error_contribution_share" for a in _slice_alerts(ev))


@pytest.mark.parametrize(
    ("metrics,expected"),
    [
        ((), None),
        (("mce",), AlertSeverity.WARNING),
        (("ece",), AlertSeverity.WARNING),
        (("brier_score",), AlertSeverity.WARNING),
        (("ece", "brier_score"), AlertSeverity.HIGH),
    ],
)
def test_calibration_degradation_flag_combinations(
    metrics: tuple[str, ...], expected: AlertSeverity | None
) -> None:
    alerts = evaluate_model_monitoring_alerts(
        _monitor(performance_comparison=_comparison(*metrics)), AlertConfig()
    )
    calibration = [a for a in alerts if a.alert_type.value == "calibration"]
    assert (calibration[0].severity if calibration else None) == expected
    assert len(calibration) == int(expected is not None)


@pytest.mark.parametrize(
    ("severity,code,expected"),
    [
        (IssueSeverity.BLOCKING, "BAD_SCHEMA", AlertSeverity.CRITICAL),
        (IssueSeverity.WARNING, "MISSING_VALUES", AlertSeverity.WARNING),
        (IssueSeverity.WARNING, "UNEXPECTED_CATEGORICAL_VALUES", AlertSeverity.WARNING),
        (IssueSeverity.WARNING, "OTHER_WARNING", None),
    ],
)
def test_quality_issue_flag_consumption(
    severity: IssueSeverity, code: str, expected: AlertSeverity | None
) -> None:
    issue = ValidationIssue(code=code, severity=severity, message="Controlled issue")
    quality = _quality().model_copy(
        update={
            "is_valid": severity != IssueSeverity.BLOCKING,
            "blocking_errors": [issue] if severity == IssueSeverity.BLOCKING else [],
            "warnings": [issue] if severity == IssueSeverity.WARNING else [],
        }
    )
    alerts = evaluate_data_quality_alerts(_quality(), quality)
    assert (alerts[0].severity if alerts else None) == expected


@pytest.mark.parametrize("available", [False, True])
def test_current_performance_capability_flag_consumption(available: bool) -> None:
    monitor = _monitor()
    monitor.capability.can_evaluate_current_performance = available
    alerts = evaluate_model_monitoring_alerts(monitor, AlertConfig())
    assert any(a.metric_name == "label_coverage_pct" for a in alerts) is not available


def test_invalid_monitoring_blocks_downstream_alerts() -> None:
    monitor = _monitor(performance_comparison=_comparison("accuracy", "precision"))
    monitor.validation_passed = False
    assert evaluate_model_monitoring_alerts(monitor, AlertConfig()) == []
