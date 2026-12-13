"""Unified Day 3 model monitoring orchestrator."""

from __future__ import annotations

import pandas as pd

from backend.app.core.logging import get_logger
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import (
    MetricStatus,
    ModelMonitoringReport,
    MonitoringCapability,
    MonitoringConfig,
)
from backend.engines.data_quality import DataQualityEngine
from backend.engines.monitoring.calibration import evaluate_calibration
from backend.engines.monitoring.comparator import compare_performance
from backend.engines.monitoring.confidence import encode_binary_labels
from backend.engines.monitoring.performance import evaluate_performance
from backend.engines.monitoring.prediction_drift import evaluate_model_output_drift
from backend.engines.monitoring.silent_failures import detect_silent_failures

logger = get_logger(__name__)


def detect_monitoring_capabilities(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    contract: DataContract,
    config: MonitoringConfig,
) -> tuple[MonitoringCapability, float | None, float | None]:
    """Inspect contract and dataset label availability to determine supported metrics."""
    has_outputs = contract.monitoring_mode in (
        MonitoringMode.FEATURES_AND_PREDICTIONS,
        MonitoringMode.FULL,
    ) and bool(
        contract.prediction_column
        and contract.probability_column
        and contract.prediction_column in reference_df.columns
        and contract.prediction_column in current_df.columns
        and contract.probability_column in reference_df.columns
        and contract.probability_column in current_df.columns
    )

    ref_cov: float | None = None
    cur_cov: float | None = None
    ref_labeled = False
    cur_labeled = False

    gt_col = contract.ground_truth_column
    if has_outputs and gt_col:
        if gt_col in reference_df.columns and len(reference_df) > 0:
            ref_enc = encode_binary_labels(
                reference_df[gt_col], contract.positive_label, contract.negative_label
            )
            ref_n_labeled = int(ref_enc.notna().sum())
            ref_cov = round((ref_n_labeled / len(reference_df)) * 100.0, 4)
            ref_labeled = ref_n_labeled >= config.min_labeled_samples
        else:
            ref_cov = 0.0

        if gt_col in current_df.columns and len(current_df) > 0:
            cur_enc = encode_binary_labels(
                current_df[gt_col], contract.positive_label, contract.negative_label
            )
            cur_n_labeled = int(cur_enc.notna().sum())
            cur_cov = round((cur_n_labeled / len(current_df)) * 100.0, 4)
            cur_labeled = cur_n_labeled >= config.min_labeled_samples
        else:
            cur_cov = 0.0

    notes: list[str] = []
    if not has_outputs:
        notes.append(
            "Model predictions and probabilities are not available; "
            "only feature-level monitoring is supported."
        )
    elif not ref_labeled and not cur_labeled:
        notes.append(
            "Ground-truth labels are unavailable or insufficient in both datasets; "
            "output drift is available, but performance, calibration, and failure "
            "confirmation are unavailable."
        )
    elif not cur_labeled:
        notes.append(
            "Current ground-truth labels are unavailable or insufficient; "
            "current performance, calibration, and comparison are unavailable."
        )

    cap = MonitoringCapability(
        mode=contract.monitoring_mode,
        can_monitor_features=True,
        can_monitor_predictions=has_outputs,
        can_monitor_probabilities=has_outputs,
        can_monitor_confidence=has_outputs,
        reference_labeled=ref_labeled,
        current_labeled=cur_labeled,
        can_evaluate_reference_performance=has_outputs and ref_labeled,
        can_evaluate_current_performance=has_outputs and cur_labeled,
        can_compare_performance=has_outputs and ref_labeled and cur_labeled,
        notes=notes,
    )
    return cap, ref_cov, cur_cov


class ModelMonitor:
    """Orchestrator for Day 3 model performance, calibration, output drift, and silent failures."""

    def __init__(self, quality_engine: DataQualityEngine | None = None) -> None:
        self._quality_engine = quality_engine or DataQualityEngine()

    def evaluate(
        self,
        reference_df: pd.DataFrame,
        current_df: pd.DataFrame,
        contract: DataContract,
        *,
        config: MonitoringConfig | None = None,
    ) -> ModelMonitoringReport:
        """Run quality validation and Day 3 model monitoring on reference and current datasets."""
        cfg = config or MonitoringConfig()

        ref_quality = self._quality_engine.evaluate(
            reference_df, contract, dataset_role="reference"
        )
        cur_quality = self._quality_engine.evaluate(
            current_df, contract, reference_df=reference_df, dataset_role="current"
        )

        blocking_errors = [
            f"[reference] {err.code}: {err.message}" for err in ref_quality.blocking_errors
        ] + [f"[current] {err.code}: {err.message}" for err in cur_quality.blocking_errors]
        quality_warnings = [f"[reference] {w.message}" for w in ref_quality.warnings] + [
            f"[current] {w.message}" for w in cur_quality.warnings
        ]

        capability, ref_cov, cur_cov = detect_monitoring_capabilities(
            reference_df, current_df, contract, cfg
        )

        limitations = [
            "High predicted-class confidence is not proof of correctness.",
            "Unlabeled predictions cannot be confirmed as model failures.",
            "Partial ground truth may introduce selection bias relative to the full batch.",
            "Performance degradation or output drift alone does not prove concept drift "
            "or justify retraining.",
        ]

        if blocking_errors:
            availability = {
                "prediction_drift": MetricStatus.BLOCKED_BY_QUALITY,
                "probability_drift": MetricStatus.BLOCKED_BY_QUALITY,
                "confidence_drift": MetricStatus.BLOCKED_BY_QUALITY,
                "reference_performance": MetricStatus.BLOCKED_BY_QUALITY,
                "current_performance": MetricStatus.BLOCKED_BY_QUALITY,
                "reference_calibration": MetricStatus.BLOCKED_BY_QUALITY,
                "current_calibration": MetricStatus.BLOCKED_BY_QUALITY,
                "reference_silent_failures": MetricStatus.BLOCKED_BY_QUALITY,
                "current_silent_failures": MetricStatus.BLOCKED_BY_QUALITY,
                "performance_comparison": MetricStatus.BLOCKED_BY_QUALITY,
            }
            logger.warning(
                "Model monitoring blocked by data quality errors",
                extra={"context": {"blocking_errors": len(blocking_errors)}},
            )
            return ModelMonitoringReport(
                validation_passed=False,
                blocking_errors=blocking_errors,
                quality_warnings=quality_warnings,
                capability=capability,
                reference_label_coverage_pct=ref_cov,
                current_label_coverage_pct=cur_cov,
                metric_availability=availability,
                limitations=limitations,
                config=cfg,
            )

        pred_drift = None
        prob_drift = None
        conf_drift = None
        if capability.can_monitor_predictions:
            pred_drift, prob_drift, conf_drift = evaluate_model_output_drift(
                reference_df, current_df, contract, cfg
            )

        ref_perf, ref_cm = (
            evaluate_performance(reference_df, contract, cfg)
            if capability.can_monitor_predictions
            else (None, None)
        )
        cur_perf, cur_cm = (
            evaluate_performance(current_df, contract, cfg)
            if capability.can_monitor_predictions
            else (None, None)
        )

        ref_cal = (
            evaluate_calibration(reference_df, contract, cfg)
            if capability.can_monitor_predictions
            else None
        )
        cur_cal = (
            evaluate_calibration(current_df, contract, cfg)
            if capability.can_monitor_predictions
            else None
        )

        ref_sf = (
            detect_silent_failures(reference_df, contract, cfg)
            if capability.can_monitor_predictions
            else None
        )
        cur_sf = (
            detect_silent_failures(current_df, contract, cfg)
            if capability.can_monitor_predictions
            else None
        )

        comparison = (
            compare_performance(ref_perf, cur_perf, ref_cal, cur_cal, cfg)
            if (ref_perf is not None and cur_perf is not None)
            else None
        )

        availability = {
            "prediction_drift": pred_drift.status if pred_drift else MetricStatus.UNAVAILABLE,
            "probability_drift": prob_drift.status if prob_drift else MetricStatus.UNAVAILABLE,
            "confidence_drift": conf_drift.status if conf_drift else MetricStatus.UNAVAILABLE,
            "reference_performance": ref_perf.status if ref_perf else MetricStatus.UNAVAILABLE,
            "current_performance": cur_perf.status if cur_perf else MetricStatus.UNAVAILABLE,
            "reference_calibration": ref_cal.status if ref_cal else MetricStatus.UNAVAILABLE,
            "current_calibration": cur_cal.status if cur_cal else MetricStatus.UNAVAILABLE,
            "reference_silent_failures": ref_sf.status if ref_sf else MetricStatus.UNAVAILABLE,
            "current_silent_failures": cur_sf.status if cur_sf else MetricStatus.UNAVAILABLE,
            "performance_comparison": (
                comparison.status if comparison else MetricStatus.UNAVAILABLE
            ),
        }

        logger.info(
            "Completed model monitoring evaluation",
            extra={
                "context": {
                    "mode": capability.mode.value,
                    "reference_labeled": capability.reference_labeled,
                    "current_labeled": capability.current_labeled,
                }
            },
        )
        return ModelMonitoringReport(
            validation_passed=True,
            blocking_errors=[],
            quality_warnings=quality_warnings,
            capability=capability,
            reference_label_coverage_pct=ref_cov,
            current_label_coverage_pct=cur_cov,
            prediction_drift=pred_drift,
            probability_drift=prob_drift,
            confidence_drift=conf_drift,
            reference_performance=ref_perf,
            current_performance=cur_perf,
            reference_confusion_matrix=ref_cm,
            current_confusion_matrix=cur_cm,
            reference_calibration=ref_cal,
            current_calibration=cur_cal,
            reference_silent_failures=ref_sf,
            current_silent_failures=cur_sf,
            performance_comparison=comparison,
            metric_availability=availability,
            limitations=limitations,
            config=cfg,
        )
