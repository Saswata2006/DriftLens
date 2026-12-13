"""Evidence-based, deterministic corrective recommendation engine."""

from __future__ import annotations

from backend.app.schemas.alerts import (
    ALERT_SEVERITY_RANK,
    AlertSeverity,
    AlertSummary,
    AlertType,
    Recommendation,
)
from backend.app.schemas.drift import DatasetDriftReport, DriftStatus
from backend.app.schemas.monitoring import DegradationStatus, ModelMonitoringReport
from backend.app.schemas.quality import DataQualityReport
from backend.app.schemas.slices import SliceAnalysisReport


class RecommendationEngine:
    """Generates non-prescriptive, evidence-backed diagnostic recommendations."""

    def generate(
        self,
        *,
        ref_quality: DataQualityReport,
        cur_quality: DataQualityReport,
        input_drift: DatasetDriftReport | None,
        model_monitoring: ModelMonitoringReport,
        slice_analysis: SliceAnalysisReport | None,
        alert_summary: AlertSummary,
    ) -> list[Recommendation]:
        """Produce deterministic diagnostic recommendations from observed evidence."""
        recs: list[Recommendation] = []

        # 1. Data quality / schema / probability pipeline issues
        if not ref_quality.is_valid or not cur_quality.is_valid:
            bad_probs = cur_quality.invalid_probability_count > 0
            recs.append(
                Recommendation(
                    recommendation_id="rec_data_quality_blocking",
                    category="data_quality",
                    priority=AlertSeverity.CRITICAL,
                    title="Resolve blocking data quality and contract violations",
                    rationale=(
                        "Blocking data quality errors invalidate downstream performance and slice "
                        "evaluations."
                    ),
                    supporting_evidence=[
                        f"Reference valid={ref_quality.is_valid}, "
                        f"Current valid={cur_quality.is_valid}",
                        *(["Invalid probabilities outside [0, 1] detected."] if bad_probs else []),
                    ],
                    limitations=["Metrics cannot be trusted until blocking errors are resolved."],
                    next_steps=[
                        "Validate upstream data contracts and schema enforcement.",
                        (
                            "Inspect serving pipeline for invalid probabilities or labels."
                            if bad_probs
                            else "Inspect ingestion logs for duplicate IDs or non-numeric values."
                        ),
                    ],
                )
            )
            return recs

        # 2. Missing or partial ground-truth labels
        if not model_monitoring.capability.can_evaluate_current_performance:
            recs.append(
                Recommendation(
                    recommendation_id="rec_collect_ground_truth",
                    category="monitoring_availability",
                    priority=AlertSeverity.INFO,
                    title="Collect or reconcile ground-truth outcomes",
                    rationale=(
                        "Ground-truth labels are unavailable or insufficient in the current batch; "
                        "input/output drift is observable, but performance cannot be confirmed."
                    ),
                    supporting_evidence=[
                        f"Current label coverage={model_monitoring.current_label_coverage_pct}%"
                    ],
                    limitations=["Unlabeled predictions cannot be confirmed as model failures."],
                    next_steps=[
                        "Reconcile delayed outcome feeds once ground-truth labels mature.",
                        "Monitor input and output drift in the interim.",
                    ],
                )
            )

        has_input_drift = bool(
            input_drift
            and input_drift.dataset_status
            in (DriftStatus.MODERATE_DRIFT, DriftStatus.SIGNIFICANT_DRIFT)
        )
        comp = model_monitoring.performance_comparison
        degraded_metrics = (
            [
                c.metric_name
                for c in comp.comparisons
                if c.degradation_status == DegradationStatus.DEGRADED
            ]
            if comp
            else []
        )
        has_perf_degradation = any(m not in ("ece", "mce", "brier_score") for m in degraded_metrics)

        # 3. Input drift without observed degradation
        if has_input_drift and not has_perf_degradation and input_drift is not None:
            drifted_names = [
                r.feature_name for r in input_drift.feature_results if r.drift_detected
            ]
            recs.append(
                Recommendation(
                    recommendation_id="rec_drift_without_degradation",
                    category="input_drift",
                    priority=AlertSeverity.WARNING,
                    title="Investigate covariate shift without confirmed performance degradation",
                    rationale=(
                        "Input feature distributions shifted, but aggregate performance has not "
                        "degraded beyond configured tolerances (or labels are unavailable)."
                    ),
                    supporting_evidence=[f"Drifted features: {drifted_names}"],
                    limitations=["Data drift alone does not justify automatic model retraining."],
                    next_steps=[
                        "Verify upstream feature transformations and population changes.",
                        "Continue monitoring downstream performance as labels arrive.",
                    ],
                )
            )

        # 4. Performance degradation without input drift
        if has_perf_degradation and not has_input_drift:
            recs.append(
                Recommendation(
                    recommendation_id="rec_degradation_without_drift",
                    category="model_performance",
                    priority=AlertSeverity.HIGH,
                    title="Investigate performance degradation without input-feature drift",
                    rationale=(
                        "Model performance degraded despite stable input-feature distributions, "
                        "suggesting potential outcome-relationship shifts or pipeline changes."
                    ),
                    supporting_evidence=[f"Degraded metrics: {degraded_metrics}"],
                    limitations=[
                        "Aggregate degradation does not isolate causal mechanism "
                        "without deeper inspection."
                    ],
                    next_steps=[
                        "Inspect label quality, outcome definitions, and upstream transforms.",
                        "Review deployment changes and worst-performing population slices.",
                    ],
                )
            )
        elif has_perf_degradation and has_input_drift:
            recs.append(
                Recommendation(
                    recommendation_id="rec_evaluate_retraining",
                    category="model_performance",
                    priority=AlertSeverity.HIGH,
                    title=(
                        "Evaluate model recalibration or retraining on representative labeled data"
                    ),
                    rationale=(
                        "Persistent or material performance degradation coincides with "
                        "distribution shift."
                    ),
                    supporting_evidence=[f"Degraded metrics: {degraded_metrics}"],
                    limitations=[
                        "Any retraining must be independently validated on "
                        "recent representative data."
                    ],
                    next_steps=[
                        "Inspect affected slices and error types before deciding on retraining.",
                        "Evaluate candidate retrained models against an independent holdout set.",
                    ],
                )
            )

        # 5. Calibration deterioration
        if any(m in ("ece", "brier_score") for m in degraded_metrics):
            recs.append(
                Recommendation(
                    recommendation_id="rec_recalibration",
                    category="calibration",
                    priority=AlertSeverity.WARNING,
                    title="Evaluate probability recalibration on recent labeled data",
                    rationale="Probability calibration metrics (ECE or Brier score) deteriorated.",
                    supporting_evidence=[
                        m for m in degraded_metrics if m in ("ece", "brier_score", "mce")
                    ],
                    limitations=[
                        "Verify calibration bin sample sizes before fitting a calibrator."
                    ],
                    next_steps=[
                        "Inspect reliability diagram bins for over- or under-confidence.",
                        "Evaluate post-hoc calibration (Platt/isotonic) on held-out labeled data.",
                    ],
                )
            )

        # 6. Weak population slice
        slice_alerts = [
            a for a in alert_summary.alerts if a.alert_type == AlertType.SLICE_PERFORMANCE
        ]
        if slice_alerts and slice_analysis and slice_analysis.ranked_slices:
            top = slice_analysis.ranked_slices[0]
            recs.append(
                Recommendation(
                    recommendation_id="rec_inspect_weak_slice",
                    category="slice_debugging",
                    priority=AlertSeverity.HIGH
                    if any(a.severity == AlertSeverity.HIGH for a in slice_alerts)
                    else AlertSeverity.WARNING,
                    title=f"Inspect underperforming supported slice '{top.slice_name}'",
                    rationale=(
                        "Exploratory slice analysis identified a supported segment trailing "
                        "overall or reference performance."
                    ),
                    supporting_evidence=[top.reason],
                    limitations=[
                        "Slice associations are exploratory and not causal proof "
                        "or fairness certification."
                    ],
                    next_steps=[
                        "Inspect sample support, representation, error types (FP vs FN), "
                        "and within-slice drift.",
                        "Review feature quality and operational context for this segment.",
                    ],
                )
            )

        recs.sort(key=lambda r: (-ALERT_SEVERITY_RANK[r.priority], r.recommendation_id))
        return recs
