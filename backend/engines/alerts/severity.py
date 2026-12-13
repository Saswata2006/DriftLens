"""Overall monitoring status precedence rules."""

from __future__ import annotations

from backend.app.schemas.alerts import (
    Alert,
    AlertConfig,
    AlertSeverity,
    OverallMonitoringStatus,
)
from backend.app.schemas.drift import DatasetDriftReport
from backend.app.schemas.monitoring import ModelMonitoringReport
from backend.app.schemas.quality import DataQualityReport


def determine_overall_status(
    *,
    ref_quality: DataQualityReport,
    cur_quality: DataQualityReport,
    input_drift: DatasetDriftReport | None,
    model_monitoring: ModelMonitoringReport,
    alerts: list[Alert],
    alert_config: AlertConfig,
    full_counts_by_severity: dict[str, int] | None = None,
) -> tuple[OverallMonitoringStatus, list[str]]:
    """Determine overall monitoring status using explicit deterministic precedence.

    Precedence order:
        1. ``invalid_input``: blocking data quality errors in reference or current.
        2. ``critical``: any critical alert.
        3. ``action_required``: any high-severity alert (never suppressed by limited visibility).
        4. ``insufficient_data``: zero evaluated features or low drift evaluation coverage.
        5. ``limited_visibility``: ground truth missing/insufficient in current dataset.
        6. ``warning``: any warning alert.
        7. ``healthy``: labeled, validated, and no warning/high/critical alerts.
    """
    reasons: list[str] = []

    if not ref_quality.is_valid or not cur_quality.is_valid:
        reasons.append(
            "Blocking data quality validation errors detected in reference or current dataset."
        )
        return OverallMonitoringStatus.INVALID_INPUT, reasons

    counts = full_counts_by_severity or {}
    critical_count = counts.get(
        "critical", sum(a.severity == AlertSeverity.CRITICAL for a in alerts)
    )
    if critical_count:
        reasons.append(f"{critical_count} critical alert(s) triggered.")
        return OverallMonitoringStatus.CRITICAL, reasons

    high_count = counts.get("high", sum(a.severity == AlertSeverity.HIGH for a in alerts))
    if high_count:
        reasons.append(f"{high_count} high-severity alert(s) require investigation.")
        return OverallMonitoringStatus.ACTION_REQUIRED, reasons

    if input_drift is not None and (
        input_drift.evaluated_features == 0
        or input_drift.evaluation_coverage < alert_config.min_input_drift_coverage
    ):
        reasons.append(
            f"Input drift evaluation coverage ({input_drift.evaluation_coverage:.1%}) "
            f"is below minimum threshold ({alert_config.min_input_drift_coverage:.1%})."
        )
        return OverallMonitoringStatus.INSUFFICIENT_DATA, reasons

    cap = model_monitoring.capability
    if not cap.can_evaluate_current_performance:
        reasons.append(
            "Current ground-truth labels are unavailable or insufficient; "
            "model performance and silent failures cannot be confirmed."
        )
        return OverallMonitoringStatus.LIMITED_VISIBILITY, reasons

    if not cap.can_evaluate_reference_performance:
        reasons.append(
            "Reference labels are unavailable or insufficient; performance change "
            "cannot be verified."
        )
        return OverallMonitoringStatus.LIMITED_VISIBILITY, reasons

    warning_count = counts.get("warning", sum(a.severity == AlertSeverity.WARNING for a in alerts))
    if warning_count:
        reasons.append(f"{warning_count} warning alert(s) detected.")
        return OverallMonitoringStatus.WARNING, reasons

    reasons.append("All quality, drift, performance, calibration, and slice checks passed.")
    return OverallMonitoringStatus.HEALTHY, reasons
