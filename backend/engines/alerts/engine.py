"""Alert deduplication, deterministic sorting, and summary construction."""

from __future__ import annotations

from backend.app.schemas.alerts import (
    ALERT_SEVERITY_RANK,
    Alert,
    AlertConfig,
    AlertSeverity,
    AlertSummary,
    AlertType,
)
from backend.app.schemas.drift import DatasetDriftReport
from backend.app.schemas.monitoring import ModelMonitoringReport
from backend.app.schemas.quality import DataQualityReport
from backend.app.schemas.slices import SliceAnalysisReport, SliceConfig
from backend.engines.alerts.rules import (
    evaluate_data_quality_alerts,
    evaluate_input_drift_alerts,
    evaluate_model_monitoring_alerts,
    evaluate_slice_alerts,
)


class AlertEngine:
    """Evaluates all alert rules, deduplicates, and ranks deterministically."""

    def evaluate(
        self,
        *,
        ref_quality: DataQualityReport,
        cur_quality: DataQualityReport,
        input_drift: DatasetDriftReport | None,
        model_monitoring: ModelMonitoringReport,
        slice_analysis: SliceAnalysisReport | None,
        slice_config: SliceConfig,
        alert_config: AlertConfig | None = None,
    ) -> AlertSummary:
        """Generate deduplicated, severity-ranked alerts."""
        cfg = alert_config or AlertConfig()

        all_alerts: list[Alert] = []
        all_alerts.extend(evaluate_data_quality_alerts(ref_quality, cur_quality))
        all_alerts.extend(evaluate_input_drift_alerts(input_drift, cfg))
        all_alerts.extend(evaluate_model_monitoring_alerts(model_monitoring, cfg))

        slice_alerts, truncated, total_slice_before_cap = evaluate_slice_alerts(
            slice_analysis, slice_config, cfg
        )
        # Rank before display capping so high-severity slice evidence cannot be hidden.
        slice_alerts.sort(
            key=lambda a: (-ALERT_SEVERITY_RANK[a.severity], a.affected_entity, a.alert_id)
        )
        uncapped_availability = [
            a for a in slice_alerts if a.alert_type == AlertType.MONITORING_AVAILABILITY
        ]
        slice_performance_alerts = [
            a for a in slice_alerts if a.alert_type == AlertType.SLICE_PERFORMANCE
        ]
        shown_slice_alerts = (
            slice_performance_alerts[: cfg.max_slice_alerts] + uncapped_availability
        )
        all_alerts.extend(shown_slice_alerts)
        full_slice_counts = {sev.value: 0 for sev in AlertSeverity}
        for alert in slice_alerts:
            full_slice_counts[alert.severity.value] += 1

        # Deduplicate by alert_id, keeping highest severity
        deduped: dict[str, Alert] = {}
        for alert in all_alerts:
            existing = deduped.get(alert.alert_id)
            if existing is None or (
                ALERT_SEVERITY_RANK[alert.severity] > ALERT_SEVERITY_RANK[existing.severity]
            ):
                deduped[alert.alert_id] = alert

        ordered = sorted(
            deduped.values(),
            key=lambda a: (
                -ALERT_SEVERITY_RANK[a.severity],
                a.alert_type.value,
                a.affected_entity,
                a.alert_id,
            ),
        )

        counts = {sev.value: 0 for sev in AlertSeverity}
        for alert in ordered:
            counts[alert.severity.value] += 1
        for severity in counts:
            counts[severity] += max(
                0,
                full_slice_counts[severity]
                - sum(1 for a in shown_slice_alerts if a.severity.value == severity),
            )

        return AlertSummary(
            policy_version="evidence_v2",
            total_alerts=sum(counts.values()),
            counts_by_severity=counts,
            slice_alerts_truncated=truncated,
            total_slice_alerts_before_cap=total_slice_before_cap,
            alerts=ordered,
        )
