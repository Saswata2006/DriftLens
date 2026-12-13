"""Conflict matrix for the documented Day 4 overall-status precedence."""

from __future__ import annotations

import pytest
from backend.app.schemas.alerts import (
    Alert,
    AlertConfig,
    AlertSeverity,
    AlertType,
    OverallMonitoringStatus,
)
from backend.app.schemas.data_contract import MonitoringMode
from backend.app.schemas.drift import DatasetDriftReport, DriftConfig, DriftStatus
from backend.app.schemas.monitoring import (
    MetricStatus,
    ModelMonitoringReport,
    MonitoringCapability,
    MonitoringConfig,
)
from backend.app.schemas.quality import DataQualityReport, IssueSeverity, ValidationIssue
from backend.engines.alerts.severity import determine_overall_status


def _quality(role: str, *, invalid: bool = False) -> DataQualityReport:
    return DataQualityReport(
        dataset_role=role,
        is_valid=not invalid,
        row_count=100,
        column_count=1,
        column_names=["x"],
        detected_types={"x": "float64"},
        missing_values={"x": 0},
        missing_value_percentages={"x": 0.0},
        duplicate_row_count=0,
        blocking_errors=(
            [
                ValidationIssue(
                    code="INVALID_INPUT",
                    severity=IssueSeverity.BLOCKING,
                    message="Invalid controlled input.",
                )
            ]
            if invalid
            else []
        ),
    )


def _drift(*, insufficient: bool = False) -> DatasetDriftReport:
    evaluated = 0 if insufficient else 1
    return DatasetDriftReport(
        total_features=1,
        evaluated_features=evaluated,
        drifted_features=0,
        stable_features=evaluated,
        moderate_drift_count=0,
        significant_drift_count=0,
        insufficient_data_count=0,
        unavailable_features=1 - evaluated,
        drift_share=0.0,
        evaluation_coverage=float(evaluated),
        dataset_status=DriftStatus.INSUFFICIENT_DATA if insufficient else DriftStatus.STABLE,
        reference_quality_valid=True,
        current_quality_valid=True,
        config=DriftConfig(),
    )


def _monitor(
    *, reference: bool, current: bool, features_only: bool = False
) -> ModelMonitoringReport:
    capability = MonitoringCapability(
        mode=MonitoringMode.FEATURES_ONLY if features_only else MonitoringMode.FULL,
        can_monitor_features=True,
        can_monitor_predictions=not features_only,
        can_monitor_probabilities=not features_only,
        can_monitor_confidence=not features_only,
        reference_labeled=reference,
        current_labeled=current,
        can_evaluate_reference_performance=reference and not features_only,
        can_evaluate_current_performance=current and not features_only,
        can_compare_performance=reference and current and not features_only,
    )
    return ModelMonitoringReport(
        validation_passed=True,
        capability=capability,
        config=MonitoringConfig(),
        metric_availability={
            "reference_accuracy": MetricStatus.AVAILABLE
            if reference and not features_only
            else MetricStatus.UNAVAILABLE,
            "current_accuracy": MetricStatus.AVAILABLE
            if current and not features_only
            else MetricStatus.UNAVAILABLE,
        },
    )


def _alert(severity: AlertSeverity) -> Alert:
    return Alert(
        alert_id=f"controlled-{severity.value}",
        alert_type=AlertType.MODEL_PERFORMANCE,
        severity=severity,
        affected_entity="controlled",
        metric_name="accuracy",
        evidence_summary="Controlled evidence for status precedence.",
        recommended_action="Investigate the controlled finding.",
    )


@pytest.mark.parametrize(
    (
        "case",
        "invalid",
        "severity",
        "low_coverage",
        "reference",
        "current",
        "features_only",
        "omitted_high",
        "expected",
    ),
    [
        (
            "invalid_critical",
            True,
            AlertSeverity.CRITICAL,
            False,
            True,
            True,
            False,
            False,
            OverallMonitoringStatus.INVALID_INPUT,
        ),
        (
            "invalid_healthy",
            True,
            None,
            False,
            True,
            True,
            False,
            False,
            OverallMonitoringStatus.INVALID_INPUT,
        ),
        (
            "critical_unlabeled",
            False,
            AlertSeverity.CRITICAL,
            False,
            True,
            False,
            False,
            False,
            OverallMonitoringStatus.CRITICAL,
        ),
        (
            "high_unlabeled",
            False,
            AlertSeverity.HIGH,
            False,
            True,
            False,
            False,
            False,
            OverallMonitoringStatus.ACTION_REQUIRED,
        ),
        (
            "critical_low_coverage",
            False,
            AlertSeverity.CRITICAL,
            True,
            True,
            True,
            False,
            False,
            OverallMonitoringStatus.CRITICAL,
        ),
        (
            "high_low_coverage",
            False,
            AlertSeverity.HIGH,
            True,
            True,
            True,
            False,
            False,
            OverallMonitoringStatus.ACTION_REQUIRED,
        ),
        (
            "low_coverage_unlabeled",
            False,
            None,
            True,
            True,
            False,
            False,
            False,
            OverallMonitoringStatus.INSUFFICIENT_DATA,
        ),
        (
            "low_coverage_warning",
            False,
            AlertSeverity.WARNING,
            True,
            True,
            True,
            False,
            False,
            OverallMonitoringStatus.INSUFFICIENT_DATA,
        ),
        (
            "missing_reference",
            False,
            None,
            False,
            False,
            True,
            False,
            False,
            OverallMonitoringStatus.LIMITED_VISIBILITY,
        ),
        (
            "missing_current",
            False,
            None,
            False,
            True,
            False,
            False,
            False,
            OverallMonitoringStatus.LIMITED_VISIBILITY,
        ),
        (
            "features_only",
            False,
            None,
            False,
            False,
            False,
            True,
            False,
            OverallMonitoringStatus.LIMITED_VISIBILITY,
        ),
        (
            "limited_warning",
            False,
            AlertSeverity.WARNING,
            False,
            False,
            True,
            False,
            False,
            OverallMonitoringStatus.LIMITED_VISIBILITY,
        ),
        (
            "warning_visible",
            False,
            AlertSeverity.WARNING,
            False,
            True,
            True,
            False,
            False,
            OverallMonitoringStatus.WARNING,
        ),
        ("healthy", False, None, False, True, True, False, False, OverallMonitoringStatus.HEALTHY),
        (
            "omitted_high",
            False,
            AlertSeverity.WARNING,
            False,
            True,
            True,
            False,
            True,
            OverallMonitoringStatus.ACTION_REQUIRED,
        ),
    ],
)
def test_overall_status_conflict_matrix(
    case: str,
    invalid: bool,
    severity: AlertSeverity | None,
    low_coverage: bool,
    reference: bool,
    current: bool,
    features_only: bool,
    omitted_high: bool,
    expected: OverallMonitoringStatus,
) -> None:
    monitor = _monitor(reference=reference, current=current, features_only=features_only)
    original_availability = monitor.metric_availability.copy()
    displayed_alerts = [_alert(severity)] if severity is not None else []
    full_counts = {"high": 1} if omitted_high else None

    observed, reasons = determine_overall_status(
        ref_quality=_quality("reference"),
        cur_quality=_quality("current", invalid=invalid),
        input_drift=_drift(insufficient=low_coverage),
        model_monitoring=monitor,
        alerts=displayed_alerts,
        alert_config=AlertConfig(),
        full_counts_by_severity=full_counts,
    )

    assert observed == expected, case
    assert reasons, case
    # Analytical availability is a separate report dimension; status selection must
    # neither promote missing metrics to measured values nor mutate capability flags.
    assert monitor.metric_availability == original_availability
    assert monitor.capability.can_evaluate_current_performance == (current and not features_only)
    assert monitor.capability.can_evaluate_reference_performance == (
        reference and not features_only
    )
    if omitted_high:
        assert all(a.severity != AlertSeverity.HIGH for a in displayed_alerts)
        assert "high-severity" in reasons[0]
