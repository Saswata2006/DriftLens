"""Configurable, evidence-traceable alert generation rules."""

from __future__ import annotations

import hashlib
import math

from backend.app.schemas.alerts import Alert, AlertConfig, AlertSeverity, AlertType
from backend.app.schemas.drift import DatasetDriftReport, DriftStatus
from backend.app.schemas.monitoring import (
    ConfusionMatrixResult,
    DegradationStatus,
    MetricStatus,
    ModelMonitoringReport,
)
from backend.app.schemas.quality import DataQualityReport
from backend.app.schemas.slices import SliceAnalysisReport, SliceConfig, SliceSupportStatus
from backend.engines.slicing.evaluator import wilson_confidence_interval


def make_alert_id(alert_type: AlertType, entity: str, metric: str) -> str:
    """Generate a deterministic alert ID for deduplication."""
    raw = f"{alert_type.value}:{entity}:{metric}"
    return f"alert_{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:12]}"


def _accuracy_drop_supported(
    reference: ConfusionMatrixResult | None,
    current: ConfusionMatrixResult | None,
) -> bool:
    """Conservative independent-binomial accuracy evidence for alert severity."""
    if reference is None or current is None:
        return False
    ref_ci = wilson_confidence_interval(reference.tp + reference.tn, reference.eligible_count)
    cur_ci = wilson_confidence_interval(current.tp + current.tn, current.eligible_count)
    return bool(ref_ci and cur_ci and cur_ci.upper < ref_ci.lower)


def _f1_drop_supported(
    reference: ConfusionMatrixResult | None,
    current: ConfusionMatrixResult | None,
) -> bool:
    """Approximate independent F1 difference using the multinomial delta method."""
    if reference is None or current is None:
        return False

    def estimate(cm: ConfusionMatrixResult) -> tuple[float, float] | None:
        if min(cm.tp + cm.fn, cm.tn + cm.fp) < 10 or cm.eligible_count <= 0:
            return None
        tp, fp, fn = cm.tp, cm.fp, cm.fn
        denominator = 2 * tp + fp + fn
        if denominator == 0:
            return None
        value = 2 * tp / denominator
        # Multinomial covariance of (TP, FP, FN) proportions divided by n.
        p = [tp / cm.eligible_count, fp / cm.eligible_count, fn / cm.eligible_count]
        gradient = [
            2 * (p[1] + p[2]) / (2 * p[0] + p[1] + p[2]) ** 2,
            -2 * p[0] / (2 * p[0] + p[1] + p[2]) ** 2,
            -2 * p[0] / (2 * p[0] + p[1] + p[2]) ** 2,
        ]
        weighted = sum(g * q for g, q in zip(gradient, p, strict=True))
        variance = (
            sum(g * g * q for g, q in zip(gradient, p, strict=True)) - weighted * weighted
        ) / cm.eligible_count
        return value, max(0.0, variance)

    ref = estimate(reference)
    cur = estimate(current)
    if ref is None or cur is None:
        return False
    return ref[0] - cur[0] > 1.959963984540054 * math.sqrt(ref[1] + cur[1])


def evaluate_data_quality_alerts(
    ref_quality: DataQualityReport,
    cur_quality: DataQualityReport,
) -> list[Alert]:
    """Generate alerts for blocking quality errors, missing values, and unseen categories."""
    alerts: list[Alert] = []
    for role, qr in (("reference", ref_quality), ("current", cur_quality)):
        for err in qr.blocking_errors:
            entity = err.column or role
            alerts.append(
                Alert(
                    alert_id=make_alert_id(AlertType.DATA_QUALITY, f"{role}.{entity}", err.code),
                    alert_type=AlertType.DATA_QUALITY,
                    severity=AlertSeverity.CRITICAL,
                    affected_entity=f"{role}.{entity}",
                    metric_name=err.code,
                    observed_value=err.message,
                    evidence_summary=f"[{role}] Blocking quality error: {err.message}",
                    sample_support=qr.row_count,
                    recommended_action="Resolve upstream data quality or schema violation.",
                )
            )
        for warn in qr.warnings:
            if warn.code in ("MISSING_VALUES", "UNEXPECTED_CATEGORICAL_VALUES"):
                entity = warn.column or role
                alerts.append(
                    Alert(
                        alert_id=make_alert_id(
                            AlertType.DATA_QUALITY, f"{role}.{entity}", warn.code
                        ),
                        alert_type=AlertType.DATA_QUALITY,
                        severity=AlertSeverity.WARNING,
                        affected_entity=f"{role}.{entity}",
                        metric_name=warn.code,
                        observed_value=warn.message,
                        evidence_summary=f"[{role}] {warn.message}",
                        sample_support=qr.row_count,
                        recommended_action=(
                            "Inspect upstream feature pipeline for missingness or new categories."
                        ),
                    )
                )
    return alerts


def evaluate_input_drift_alerts(
    input_drift: DatasetDriftReport | None,
    alert_config: AlertConfig,
) -> list[Alert]:
    """Generate alerts for feature drift, dataset-level drift, and low coverage."""
    if input_drift is None:
        return []
    alerts: list[Alert] = []

    if input_drift.evaluation_coverage < alert_config.min_input_drift_coverage:
        alerts.append(
            Alert(
                alert_id=make_alert_id(AlertType.INPUT_DRIFT, "dataset", "evaluation_coverage"),
                alert_type=AlertType.INPUT_DRIFT,
                severity=AlertSeverity.WARNING,
                affected_entity="dataset",
                metric_name="evaluation_coverage",
                observed_value=input_drift.evaluation_coverage,
                threshold=alert_config.min_input_drift_coverage,
                evidence_summary=(
                    f"Only {input_drift.evaluated_features}/{input_drift.total_features} "
                    "features could be evaluated for drift."
                ),
                recommended_action="Investigate missing columns or insufficient sample counts.",
            )
        )

    if input_drift.dataset_status == DriftStatus.SIGNIFICANT_DRIFT:
        alerts.append(
            Alert(
                alert_id=make_alert_id(AlertType.INPUT_DRIFT, "dataset", "dataset_status"),
                alert_type=AlertType.INPUT_DRIFT,
                severity=AlertSeverity.HIGH,
                affected_entity="dataset",
                metric_name="drift_share",
                observed_value=input_drift.drift_share,
                threshold=input_drift.config.dataset_drift_share_threshold,
                evidence_summary=(
                    f"Dataset-level significant drift: {input_drift.drifted_features}/"
                    f"{input_drift.evaluated_features} features drifted."
                ),
                recommended_action=(
                    "Investigate shifted input features and monitor downstream model metrics."
                ),
            )
        )
    elif input_drift.dataset_status == DriftStatus.MODERATE_DRIFT:
        alerts.append(
            Alert(
                alert_id=make_alert_id(AlertType.INPUT_DRIFT, "dataset", "dataset_status"),
                alert_type=AlertType.INPUT_DRIFT,
                severity=AlertSeverity.WARNING,
                affected_entity="dataset",
                metric_name="drift_share",
                observed_value=input_drift.drift_share,
                threshold=input_drift.config.dataset_drift_share_threshold,
                evidence_summary=(
                    f"Dataset-level moderate drift: {input_drift.drifted_features}/"
                    f"{input_drift.evaluated_features} features drifted."
                ),
                recommended_action=(
                    "Continue monitoring shifted features for sustained covariate drift."
                ),
            )
        )

    for res in input_drift.feature_results:
        if res.status == DriftStatus.SIGNIFICANT_DRIFT:
            psi_val = res.metrics.get("psi")
            sev = (
                AlertSeverity.HIGH
                if isinstance(psi_val, (int, float)) and psi_val >= 0.50
                else AlertSeverity.WARNING
            )
            alerts.append(
                Alert(
                    alert_id=make_alert_id(AlertType.INPUT_DRIFT, res.feature_name, "psi"),
                    alert_type=AlertType.INPUT_DRIFT,
                    severity=sev,
                    affected_entity=res.feature_name,
                    metric_name="psi",
                    observed_value=psi_val,
                    threshold=input_drift.config.psi_significant_threshold,
                    evidence_summary=(
                        res.reasons[0] if res.reasons else "Significant feature drift."
                    ),
                    sample_support=res.current_count,
                    recommended_action=f"Inspect distribution shift in '{res.feature_name}'.",
                )
            )
    return alerts


def evaluate_model_monitoring_alerts(
    model_monitoring: ModelMonitoringReport,
    alert_config: AlertConfig,
) -> list[Alert]:
    """Generate alerts for output drift, performance, calibration, and availability."""
    alerts: list[Alert] = []
    if not model_monitoring.validation_passed:
        return alerts

    cap = model_monitoring.capability
    if not cap.can_evaluate_current_performance:
        alerts.append(
            Alert(
                alert_id=make_alert_id(
                    AlertType.MONITORING_AVAILABILITY, "current", "ground_truth_availability"
                ),
                alert_type=AlertType.MONITORING_AVAILABILITY,
                severity=AlertSeverity.INFO,
                affected_entity="current",
                metric_name="label_coverage_pct",
                observed_value=model_monitoring.current_label_coverage_pct,
                evidence_summary=(
                    "Ground-truth labels are unavailable or insufficient in current dataset; "
                    "performance and silent failures cannot be confirmed."
                ),
                recommended_action="Collect or reconcile delayed ground-truth outcomes.",
            )
        )

    # Output drift alerts
    if model_monitoring.prediction_drift and model_monitoring.prediction_drift.drift_detected:
        pd_res = model_monitoring.prediction_drift
        alerts.append(
            Alert(
                alert_id=make_alert_id(
                    AlertType.MODEL_OUTPUT_DRIFT, "prediction", "positive_rate_psi"
                ),
                alert_type=AlertType.MODEL_OUTPUT_DRIFT,
                severity=AlertSeverity.WARNING,
                affected_entity="prediction",
                metric_name="psi",
                observed_value=pd_res.psi,
                reference_value=pd_res.reference_positive_rate,
                evidence_summary=(
                    f"Predicted positive rate shifted from {pd_res.reference_positive_rate:.3f} "
                    f"to {pd_res.current_positive_rate:.3f} (PSI={pd_res.psi:.4f})."
                ),
                sample_support=pd_res.current_count,
                recommended_action="Check upstream features and prediction threshold behavior.",
            )
        )

    for out_res in (model_monitoring.probability_drift, model_monitoring.confidence_drift):
        if out_res and out_res.drift_detected:
            alerts.append(
                Alert(
                    alert_id=make_alert_id(
                        AlertType.MODEL_OUTPUT_DRIFT, out_res.output_name, "psi"
                    ),
                    alert_type=AlertType.MODEL_OUTPUT_DRIFT,
                    severity=AlertSeverity.WARNING,
                    affected_entity=out_res.output_name,
                    metric_name="psi",
                    observed_value=out_res.psi,
                    evidence_summary=(
                        f"{out_res.output_name.capitalize()} distribution shifted "
                        f"(PSI={out_res.psi:.4f}, KS={out_res.ks_statistic:.4f})."
                    ),
                    sample_support=out_res.current_count,
                    recommended_action=f"Inspect {out_res.output_name} distribution shift.",
                )
            )

    # Performance & calibration comparison alerts
    comp = model_monitoring.performance_comparison
    if comp and comp.status == MetricStatus.AVAILABLE:
        accuracy_evidence = _accuracy_drop_supported(
            model_monitoring.reference_confusion_matrix,
            model_monitoring.current_confusion_matrix,
        )
        f1_evidence = _f1_drop_supported(
            model_monitoring.reference_confusion_matrix,
            model_monitoring.current_confusion_matrix,
        )
        for cw in comp.comparability_warnings:
            alerts.append(
                Alert(
                    alert_id=make_alert_id(
                        AlertType.MONITORING_AVAILABILITY, "comparison", "label_coverage"
                    ),
                    alert_type=AlertType.MONITORING_AVAILABILITY,
                    severity=AlertSeverity.WARNING,
                    affected_entity="current",
                    metric_name="label_coverage_pct",
                    observed_value=comp.current_coverage_pct,
                    reference_value=comp.reference_coverage_pct,
                    evidence_summary=cw,
                    recommended_action="Verify whether labeled records represent the full batch.",
                )
            )

        degraded = [
            c for c in comp.comparisons if c.degradation_status == DegradationStatus.DEGRADED
        ]
        perf_degraded = [c for c in degraded if c.metric_name not in ("ece", "mce", "brier_score")]
        if len(perf_degraded) >= 2:
            alerts.append(
                Alert(
                    alert_id=make_alert_id(
                        AlertType.MODEL_PERFORMANCE, "model", "multiple_metrics_degraded"
                    ),
                    alert_type=AlertType.MODEL_PERFORMANCE,
                    severity=(
                        AlertSeverity.HIGH
                        if accuracy_evidence or f1_evidence
                        else AlertSeverity.WARNING
                    ),
                    affected_entity="model",
                    metric_name="degraded_metric_count",
                    observed_value=len(perf_degraded),
                    evidence_summary=(
                        f"Multiple performance metrics degraded: "
                        f"{[c.metric_name for c in perf_degraded]}."
                    ),
                    sample_support=comp.current_eligible_count,
                    recommended_action=(
                        "Investigate outcome shifts, upstream transforms, and weak slices."
                    ),
                )
            )
        for c in perf_degraded:
            sev = (
                AlertSeverity.HIGH
                if (
                    (c.metric_name == "accuracy" and accuracy_evidence)
                    or (c.metric_name == "f1_score" and f1_evidence)
                    or (c.metric_name == "roc_auc" and (accuracy_evidence or f1_evidence))
                )
                else AlertSeverity.WARNING
            )
            alerts.append(
                Alert(
                    alert_id=make_alert_id(AlertType.MODEL_PERFORMANCE, "model", c.metric_name),
                    alert_type=AlertType.MODEL_PERFORMANCE,
                    severity=sev,
                    affected_entity="model",
                    metric_name=c.metric_name,
                    observed_value=c.current_value,
                    reference_value=c.reference_value,
                    threshold=c.tolerance,
                    evidence_summary=(
                        f"{c.metric_name} changed from {c.reference_value:.4f} to "
                        f"{c.current_value:.4f} (abs_change={c.absolute_change:+.4f})."
                    ),
                    sample_support=comp.current_eligible_count,
                    recommended_action=f"Investigate degradation in {c.metric_name}.",
                )
            )

        # Calibration alerts with sparse-bin MCE guard
        cal_degraded = {
            c.metric_name: c for c in degraded if c.metric_name in ("brier_score", "ece", "mce")
        }
        cur_cal = model_monitoring.current_calibration
        has_sparse_bins = bool(
            cur_cal and any(0 < b.count < alert_config.sparse_bin_min_count for b in cur_cal.bins)
        )
        if "ece" in cal_degraded or "brier_score" in cal_degraded:
            c = cal_degraded.get("ece") or cal_degraded["brier_score"]
            sev = (
                AlertSeverity.HIGH
                if ("ece" in cal_degraded and "brier_score" in cal_degraded)
                else AlertSeverity.WARNING
            )
            alerts.append(
                Alert(
                    alert_id=make_alert_id(AlertType.CALIBRATION, "model", c.metric_name),
                    alert_type=AlertType.CALIBRATION,
                    severity=sev,
                    affected_entity="model",
                    metric_name=c.metric_name,
                    observed_value=c.current_value,
                    reference_value=c.reference_value,
                    threshold=c.tolerance,
                    evidence_summary=(
                        f"Calibration metric {c.metric_name} deteriorated from "
                        f"{c.reference_value:.4f} to {c.current_value:.4f}."
                    ),
                    sample_support=comp.current_eligible_count,
                    recommended_action="Evaluate probability recalibration on labeled data.",
                )
            )
        elif "mce" in cal_degraded:
            c = cal_degraded["mce"]
            # Sparse-bin MCE warning must NEVER independently trigger CRITICAL
            sev = AlertSeverity.INFO if has_sparse_bins else AlertSeverity.WARNING
            warn_notes = (
                [f"At least one calibration bin has < {alert_config.sparse_bin_min_count} samples."]
                if has_sparse_bins
                else []
            )
            alerts.append(
                Alert(
                    alert_id=make_alert_id(AlertType.CALIBRATION, "model", "mce"),
                    alert_type=AlertType.CALIBRATION,
                    severity=sev,
                    affected_entity="model",
                    metric_name="mce",
                    observed_value=c.current_value,
                    reference_value=c.reference_value,
                    threshold=c.tolerance,
                    evidence_summary=(
                        f"MCE deteriorated from {c.reference_value:.4f} to {c.current_value:.4f}"
                        + (" (driven by sparse bin(s))." if has_sparse_bins else ".")
                    ),
                    sample_support=comp.current_eligible_count,
                    warnings=warn_notes,
                    recommended_action=(
                        "Inspect reliability diagram bin counts before recalibrating."
                    ),
                )
            )

    # Silent failures
    sf = model_monitoring.current_silent_failures
    if sf and sf.status == MetricStatus.AVAILABLE and sf.high_confidence_error_rate is not None:
        if (
            sf.high_confidence_labeled_records >= alert_config.min_hc_support_for_alert
            and sf.high_confidence_error_rate >= alert_config.hc_error_rate_high
        ):
            alerts.append(
                Alert(
                    alert_id=make_alert_id(
                        AlertType.MODEL_PERFORMANCE, "silent_failures", "hc_error_rate"
                    ),
                    alert_type=AlertType.MODEL_PERFORMANCE,
                    severity=AlertSeverity.CRITICAL,
                    affected_entity="silent_failures",
                    metric_name="high_confidence_error_rate",
                    observed_value=sf.high_confidence_error_rate,
                    threshold=alert_config.hc_error_rate_high,
                    evidence_summary=(
                        f"{sf.high_confidence_incorrect_count}/"
                        f"{sf.high_confidence_labeled_records} high-confidence predictions "
                        f"(>= {sf.confidence_threshold:.2f}) were wrong "
                        f"({sf.high_confidence_error_rate:.1%})."
                    ),
                    sample_support=sf.high_confidence_labeled_records,
                    recommended_action="Audit high-confidence failures and decision thresholds.",
                )
            )
        elif (
            sf.high_confidence_labeled_records >= alert_config.min_hc_support_for_alert
            and sf.high_confidence_error_rate >= alert_config.hc_error_rate_warning
        ):
            alerts.append(
                Alert(
                    alert_id=make_alert_id(
                        AlertType.MODEL_PERFORMANCE, "silent_failures", "hc_error_rate"
                    ),
                    alert_type=AlertType.MODEL_PERFORMANCE,
                    severity=AlertSeverity.HIGH,
                    affected_entity="silent_failures",
                    metric_name="high_confidence_error_rate",
                    observed_value=sf.high_confidence_error_rate,
                    threshold=alert_config.hc_error_rate_warning,
                    evidence_summary=(
                        f"Elevated high-confidence error rate: "
                        f"{sf.high_confidence_error_rate:.1%} "
                        f"({sf.high_confidence_incorrect_count} errors)."
                    ),
                    sample_support=sf.high_confidence_labeled_records,
                    recommended_action="Inspect high-confidence false positives and negatives.",
                )
            )

    return alerts


def evaluate_slice_alerts(
    slice_analysis: SliceAnalysisReport | None,
    slice_config: SliceConfig,
    alert_config: AlertConfig,
) -> tuple[list[Alert], bool, int]:
    """Generate bounded, deduplicated alerts for supported slices."""
    if slice_analysis is None or not slice_analysis.validation_passed:
        return [], False, 0

    raw_slice_alerts: list[Alert] = []
    for ev in slice_analysis.all_evaluations:
        if ev.support_status != SliceSupportStatus.SUPPORTED:
            continue
        name = ev.slice_def.name
        acc_gap = ev.overall_accuracy_gap
        comp_gap = ev.complement_accuracy_gap
        cp = ev.current_performance
        rp = ev.reference_performance
        ref_cm = ev.reference_confusion_matrix
        cur_cm = ev.current_confusion_matrix
        separated_accuracy = False
        if ref_cm is not None and cur_cm is not None:
            ref_interval = wilson_confidence_interval(
                ref_cm.tp + ref_cm.tn,
                ref_cm.eligible_count,
                slice_config.wilson_confidence_level,
            )
            cur_interval = ev.wilson_accuracy or wilson_confidence_interval(
                cur_cm.tp + cur_cm.tn,
                cur_cm.eligible_count,
                slice_config.wilson_confidence_level,
            )
            separated_accuracy = bool(
                ref_interval and cur_interval and cur_interval.upper < ref_interval.lower
            )

        if (
            acc_gap is not None
            and acc_gap <= -slice_config.overall_gap_threshold
            and cp is not None
            and cp.accuracy is not None
        ):
            sev = (
                AlertSeverity.HIGH
                if (
                    acc_gap <= -2.0 * slice_config.overall_gap_threshold
                    and (
                        ev.reference_overall_accuracy_gap is None
                        or ev.reference_overall_accuracy_gap - acc_gap
                        >= slice_config.overall_gap_threshold
                    )
                    and separated_accuracy
                )
                else AlertSeverity.WARNING
            )
            raw_slice_alerts.append(
                Alert(
                    alert_id=make_alert_id(
                        AlertType.SLICE_PERFORMANCE, ev.slice_def.slice_id, "overall_accuracy_gap"
                    ),
                    alert_type=AlertType.SLICE_PERFORMANCE,
                    severity=sev,
                    affected_entity=name,
                    metric_name="overall_accuracy_gap",
                    observed_value=acc_gap,
                    threshold=-slice_config.overall_gap_threshold,
                    evidence_summary=(
                        f"Slice '{name}' accuracy ({cp.accuracy:.4f}) trails overall batch by "
                        f"{abs(acc_gap):.4f} (n={ev.current_labeled_records})."
                    ),
                    sample_support=ev.current_labeled_records,
                    recommended_action=(
                        f"Inspect representation, error types, and features in slice '{name}'."
                    ),
                )
            )
        elif (
            comp_gap is not None
            and comp_gap <= -slice_config.complement_gap_threshold
            and cp is not None
            and cp.accuracy is not None
        ):
            raw_slice_alerts.append(
                Alert(
                    alert_id=make_alert_id(
                        AlertType.SLICE_PERFORMANCE,
                        ev.slice_def.slice_id,
                        "complement_accuracy_gap",
                    ),
                    alert_type=AlertType.SLICE_PERFORMANCE,
                    severity=AlertSeverity.WARNING,
                    affected_entity=name,
                    metric_name="complement_accuracy_gap",
                    observed_value=comp_gap,
                    threshold=-slice_config.complement_gap_threshold,
                    evidence_summary=(
                        f"Slice '{name}' accuracy trails its complement by {abs(comp_gap):.4f}."
                    ),
                    sample_support=ev.current_labeled_records,
                    recommended_action=f"Inspect errors in slice '{name}'.",
                )
            )

        if (
            cp is not None
            and rp is not None
            and cp.accuracy is not None
            and rp.accuracy is not None
            and (rp.accuracy - cp.accuracy) >= slice_config.accuracy_degradation_threshold
            and separated_accuracy
        ):
            drop = rp.accuracy - cp.accuracy
            raw_slice_alerts.append(
                Alert(
                    alert_id=make_alert_id(
                        AlertType.SLICE_PERFORMANCE, ev.slice_def.slice_id, "accuracy_drop"
                    ),
                    alert_type=AlertType.SLICE_PERFORMANCE,
                    severity=AlertSeverity.HIGH,
                    affected_entity=name,
                    metric_name="accuracy_drop",
                    observed_value=drop,
                    reference_value=rp.accuracy,
                    threshold=slice_config.accuracy_degradation_threshold,
                    evidence_summary=(
                        f"Slice '{name}' accuracy dropped by {drop:.4f} "
                        f"(ref={rp.accuracy:.4f} -> cur={cp.accuracy:.4f})."
                    ),
                    sample_support=ev.current_labeled_records,
                    recommended_action=f"Investigate performance drop in slice '{name}'.",
                )
            )

        labeled_share = (
            ev.current_labeled_population_share
            if ev.current_labeled_population_share is not None
            else ev.population_shift.current_share
        )
        if (
            ev.error_contribution_share is not None
            and ev.error_contribution_share >= alert_config.slice_min_error_contribution_alert
            and ev.error_contribution_share - labeled_share
            >= alert_config.slice_min_excess_error_contribution
        ):
            raw_slice_alerts.append(
                Alert(
                    alert_id=make_alert_id(
                        AlertType.SLICE_PERFORMANCE, ev.slice_def.slice_id, "error_contribution"
                    ),
                    alert_type=AlertType.SLICE_PERFORMANCE,
                    severity=AlertSeverity.WARNING,
                    affected_entity=name,
                    metric_name="error_contribution_share",
                    observed_value=ev.error_contribution_share,
                    threshold=alert_config.slice_min_error_contribution_alert,
                    evidence_summary=(
                        f"Slice '{name}' contributes "
                        f"{ev.error_contribution_share:.1%} of batch errors "
                        f"vs {labeled_share:.1%} of labeled records."
                    ),
                    sample_support=ev.current_labeled_records,
                    recommended_action=f"Review error concentration in slice '{name}'.",
                )
            )

    total_before_cap = len(raw_slice_alerts)
    truncated = total_before_cap > alert_config.max_slice_alerts
    capped_alerts = raw_slice_alerts

    # Check label coverage disparity across evaluated slices (availability alert, not capped)
    coverages = [
        ev.current_label_coverage_pct
        for ev in slice_analysis.all_evaluations
        if ev.current_total_records >= slice_config.min_slice_records
    ]
    if coverages and (max(coverages) - min(coverages)) >= 25.0:
        capped_alerts.append(
            Alert(
                alert_id=make_alert_id(
                    AlertType.MONITORING_AVAILABILITY, "slices", "label_coverage_bias"
                ),
                alert_type=AlertType.MONITORING_AVAILABILITY,
                severity=AlertSeverity.WARNING,
                affected_entity="slices",
                metric_name="slice_label_coverage_spread",
                observed_value=max(coverages) - min(coverages),
                threshold=25.0,
                evidence_summary=(
                    f"Ground-truth label coverage varies widely across slices "
                    f"({min(coverages):.1f}% to {max(coverages):.1f}%)."
                ),
                recommended_action=(
                    "Treat slice metrics with caution; uneven labels may introduce selection bias."
                ),
            )
        )

    return capped_alerts, truncated, total_before_cap
