"""Statistical drift detection orchestrator and decision policies."""

from __future__ import annotations

from typing import Any

import pandas as pd

from backend.app.core.logging import get_logger
from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.drift import (
    SEVERITY_RANK,
    DatasetDriftReport,
    DriftConfig,
    DriftSeverity,
    DriftStatus,
    FeatureDriftResult,
)
from backend.engines.data_quality import DataQualityEngine
from backend.engines.drift.categorical import (
    CategoricalDriftOutput,
    evaluate_categorical_feature,
)
from backend.engines.drift.correction import benjamini_hochberg
from backend.engines.drift.numerical import (
    NumericalDriftOutput,
    evaluate_numerical_feature,
)

logger = get_logger(__name__)


def _decide_feature_drift(
    *,
    feature_name: str,
    feature_type: str,
    output: NumericalDriftOutput | CategoricalDriftOutput,
    adjusted_p: float | None,
    cfg: DriftConfig,
) -> FeatureDriftResult:
    """Combine statistical significance and practical effect size into a feature decision."""
    warnings = list(output.warnings)
    limitations = list(output.limitations)

    if isinstance(output, NumericalDriftOutput):
        primary_test_name = "ks_2samp" if output.ks_p_value is not None else None
        raw_p = output.ks_p_value
        metrics: dict[str, Any] = {
            "ks_statistic": output.ks_statistic,
            "ks_p_value": output.ks_p_value,
            "psi": output.psi,
            "wasserstein_distance": output.wasserstein_distance,
            "normalized_wasserstein": output.normalized_wasserstein,
            "jensen_shannon_distance": output.jensen_shannon_distance,
            "effective_bins": output.effective_bins,
            "out_of_range_low_count": output.out_of_range_low_count,
            "out_of_range_high_count": output.out_of_range_high_count,
            "is_constant_reference": output.is_constant_reference,
        }
    else:
        primary_test_name = "chi2_contingency" if output.chi2_p_value is not None else None
        raw_p = output.chi2_p_value
        metrics = {
            "psi": output.psi,
            "jensen_shannon_distance": output.jensen_shannon_distance,
            "chi2_statistic": output.chi2_statistic,
            "chi2_p_value": output.chi2_p_value,
            "chi2_assumptions_met": output.chi2_assumptions_met,
            "category_count": output.category_count,
            "unseen_categories": output.unseen_categories,
            "unseen_category_count": output.unseen_category_count,
            "unseen_category_frequency": output.unseen_category_frequency,
            "disappeared_categories": output.disappeared_categories,
            "rare_categories": output.rare_categories,
        }

    if not output.computation_available:
        is_insufficient = (
            output.reference_count < cfg.min_samples or output.current_count < cfg.min_samples
        )
        status = DriftStatus.INSUFFICIENT_DATA if is_insufficient else DriftStatus.UNAVAILABLE
        reasons = warnings or [f"Feature '{feature_name}' could not be evaluated ({status.value})."]
        return FeatureDriftResult(
            feature_name=feature_name,
            feature_type=feature_type,  # type: ignore[arg-type]
            reference_count=output.reference_count,
            current_count=output.current_count,
            reference_missing_count=output.reference_missing_count,
            current_missing_count=output.current_missing_count,
            reference_excluded_count=output.reference_excluded_count,
            current_excluded_count=output.current_excluded_count,
            metrics=metrics,
            primary_test_name=None,
            raw_p_value=None,
            adjusted_p_value=None,
            raw_statistically_significant=None,
            is_statistically_significant=None,
            is_practically_significant=False,
            status=status,
            severity=DriftSeverity.UNKNOWN,
            drift_detected=False,
            reasons=reasons,
            warnings=warnings,
            limitations=limitations,
        )

    psi_val = float(output.psi) if output.psi is not None else 0.0
    js_val = (
        float(output.jensen_shannon_distance) if output.jensen_shannon_distance is not None else 0.0
    )
    ks_val = (
        float(output.ks_statistic)
        if isinstance(output, NumericalDriftOutput) and output.ks_statistic is not None
        else 0.0
    )

    strong_effect = (psi_val >= cfg.psi_significant_threshold) or (
        js_val >= cfg.js_significant_threshold
    )
    descriptive_moderate = (psi_val >= cfg.psi_moderate_threshold) or (
        js_val >= cfg.js_moderate_threshold
    )
    ks_effect = isinstance(output, NumericalDriftOutput) and (ks_val >= cfg.ks_effect_threshold)
    moderate_effect = descriptive_moderate or ks_effect
    is_practical = strong_effect or moderate_effect

    raw_sig = (raw_p < cfg.alpha) if raw_p is not None else None
    adj_sig = (adjusted_p < cfg.alpha) if adjusted_p is not None else None

    reasons: list[str] = []
    if adj_sig is not None:
        if adj_sig and strong_effect:
            status = DriftStatus.SIGNIFICANT_DRIFT
            severity = DriftSeverity.HIGH
            drift_detected = True
            reasons.append(
                f"Statistically significant after FDR correction "
                f"(adj_p={adjusted_p:.4g} < {cfg.alpha}) "
                f"with strong practical effect (PSI={psi_val:.4f}, JS={js_val:.4f})."
            )
        elif adj_sig and moderate_effect:
            status = DriftStatus.MODERATE_DRIFT
            severity = DriftSeverity.MODERATE
            drift_detected = True
            reasons.append(
                f"Statistically significant after FDR correction "
                f"(adj_p={adjusted_p:.4g} < {cfg.alpha}) "
                f"with moderate practical effect (PSI={psi_val:.4f}, JS={js_val:.4f})."
            )
        elif not adj_sig and strong_effect:
            status = DriftStatus.MODERATE_DRIFT
            severity = DriftSeverity.MODERATE
            drift_detected = True
            reasons.append(
                f"Descriptive effect exceeds significant threshold "
                f"(PSI={psi_val:.4f}, JS={js_val:.4f}), "
                f"but not statistically significant after FDR correction (adj_p={adjusted_p:.4g})."
            )
        elif not adj_sig and descriptive_moderate:
            status = DriftStatus.MODERATE_DRIFT
            severity = DriftSeverity.LOW
            drift_detected = True
            reasons.append(
                f"Descriptive effect exceeds moderate threshold "
                f"(PSI={psi_val:.4f}, JS={js_val:.4f}) "
                f"without statistical significance (adj_p={adjusted_p:.4g})."
            )
        else:
            status = DriftStatus.STABLE
            severity = DriftSeverity.NONE
            drift_detected = False
            if adj_sig:
                reasons.append(
                    f"Statistically significant difference (adj_p={adjusted_p:.4g}) falls below "
                    "practical effect-size thresholds; classified as stable."
                )
            else:
                reasons.append(
                    "No statistically or practically significant distribution shift detected."
                )
    else:
        # Hypothesis test unavailable (e.g., chi-square assumptions failed) -> descriptive only
        if strong_effect:
            status = DriftStatus.SIGNIFICANT_DRIFT
            severity = DriftSeverity.HIGH
            drift_detected = True
            reasons.append(
                f"Descriptive drift exceeds significant threshold "
                f"(PSI={psi_val:.4f}, JS={js_val:.4f}); "
                "hypothesis test unavailable."
            )
        elif descriptive_moderate:
            status = DriftStatus.MODERATE_DRIFT
            severity = DriftSeverity.MODERATE
            drift_detected = True
            reasons.append(
                f"Descriptive drift exceeds moderate threshold "
                f"(PSI={psi_val:.4f}, JS={js_val:.4f}); "
                "hypothesis test unavailable."
            )
        else:
            status = DriftStatus.STABLE
            severity = DriftSeverity.NONE
            drift_detected = False
            reasons.append(
                "Descriptive metrics within stable bounds (hypothesis test unavailable)."
            )

    return FeatureDriftResult(
        feature_name=feature_name,
        feature_type=feature_type,  # type: ignore[arg-type]
        reference_count=output.reference_count,
        current_count=output.current_count,
        reference_missing_count=output.reference_missing_count,
        current_missing_count=output.current_missing_count,
        reference_excluded_count=output.reference_excluded_count,
        current_excluded_count=output.current_excluded_count,
        metrics=metrics,
        primary_test_name=primary_test_name,
        raw_p_value=raw_p,
        adjusted_p_value=adjusted_p,
        raw_statistically_significant=raw_sig,
        is_statistically_significant=adj_sig,
        is_practically_significant=is_practical,
        status=status,
        severity=severity,
        drift_detected=drift_detected,
        reasons=reasons,
        warnings=warnings,
        limitations=limitations,
    )


class DriftDetector:
    """Model-agnostic statistical data drift detector for tabular datasets."""

    def __init__(self, quality_engine: DataQualityEngine | None = None) -> None:
        self._quality_engine = quality_engine or DataQualityEngine()

    def detect(
        self,
        reference_df: pd.DataFrame,
        current_df: pd.DataFrame,
        contract: DataContract,
        *,
        config: DriftConfig | None = None,
    ) -> DatasetDriftReport:
        """Run data quality checks and statistical drift detection across configured features.

        Metadata columns (IDs, timestamps, predictions, probabilities, and
        ground-truth labels) are strictly excluded from input-feature drift.
        """
        cfg = config or DriftConfig()

        ref_quality = self._quality_engine.evaluate(
            reference_df, contract, dataset_role="reference"
        )
        cur_quality = self._quality_engine.evaluate(
            current_df, contract, reference_df=reference_df, dataset_role="current"
        )
        quality_warnings = [w.message for w in cur_quality.warnings]
        quality_blocking_errors = [
            f"reference: {issue.message}" for issue in ref_quality.blocking_errors
        ] + [f"current: {issue.message}" for issue in cur_quality.blocking_errors]

        raw_outputs: dict[
            str, tuple[str, NumericalDriftOutput | CategoricalDriftOutput, DriftConfig]
        ] = {}
        missing_features: dict[str, str] = {}
        p_values_family: dict[str, float | None] = {}

        for col in contract.numerical_features:
            f_cfg = cfg.resolve_for_feature(col)
            if col not in reference_df.columns or col not in current_df.columns:
                missing_features[col] = "numerical"
                p_values_family[col] = None
                continue
            out = evaluate_numerical_feature(
                reference_df[col],
                current_df[col],
                num_bins=f_cfg.num_bins,
                smoothing_epsilon=f_cfg.smoothing_epsilon,
                min_samples=f_cfg.min_samples,
            )
            raw_outputs[col] = ("numerical", out, f_cfg)
            p_values_family[col] = out.ks_p_value if out.computation_available else None

        for col in contract.categorical_features:
            f_cfg = cfg.resolve_for_feature(col)
            if col not in reference_df.columns or col not in current_df.columns:
                missing_features[col] = "categorical"
                p_values_family[col] = None
                continue
            out = evaluate_categorical_feature(
                reference_df[col],
                current_df[col],
                smoothing_epsilon=f_cfg.smoothing_epsilon,
                min_samples=f_cfg.min_samples,
                max_cardinality=f_cfg.max_categorical_cardinality,
                chi2_min_expected_freq=f_cfg.chi2_min_expected_freq,
                chi2_max_low_expected_pct=f_cfg.chi2_max_low_expected_pct,
                missing_value_policy=f_cfg.missing_value_policy,
            )
            raw_outputs[col] = ("categorical", out, f_cfg)
            p_values_family[col] = out.chi2_p_value if out.computation_available else None

        adjusted_p_values = benjamini_hochberg(p_values_family)

        feature_results: list[FeatureDriftResult] = []
        for col, (ftype, out, f_cfg) in raw_outputs.items():
            feature_results.append(
                _decide_feature_drift(
                    feature_name=col,
                    feature_type=ftype,
                    output=out,
                    adjusted_p=adjusted_p_values.get(col),
                    cfg=f_cfg,
                )
            )

        for col, ftype in missing_features.items():
            feature_results.append(
                FeatureDriftResult(
                    feature_name=col,
                    feature_type=ftype,  # type: ignore[arg-type]
                    reference_count=0,
                    current_count=0,
                    reference_missing_count=0,
                    current_missing_count=0,
                    reference_excluded_count=0,
                    current_excluded_count=0,
                    status=DriftStatus.UNAVAILABLE,
                    severity=DriftSeverity.UNKNOWN,
                    drift_detected=False,
                    reasons=[
                        f"Feature column '{col}' is missing from reference or current dataset."
                    ],
                    warnings=[f"Missing column '{col}'."],
                )
            )

        # Rank features by severity descending, then drift_detected, then PSI, then name
        feature_results.sort(
            key=lambda r: (
                -SEVERITY_RANK[r.severity],
                not r.drift_detected,
                -(float(r.metrics["psi"]) if r.metrics.get("psi") is not None else -1.0),
                r.feature_name,
            )
        )

        total_features = len(contract.feature_columns)
        unavailable_or_insufficient = (
            DriftStatus.INSUFFICIENT_DATA,
            DriftStatus.UNAVAILABLE,
        )
        evaluated_features = sum(
            1 for r in feature_results if r.status not in unavailable_or_insufficient
        )
        drifted_features = sum(1 for r in feature_results if r.drift_detected)
        moderate_count = sum(1 for r in feature_results if r.status == DriftStatus.MODERATE_DRIFT)
        significant_count = sum(
            1 for r in feature_results if r.status == DriftStatus.SIGNIFICANT_DRIFT
        )
        insufficient_count = sum(
            1 for r in feature_results if r.status == DriftStatus.INSUFFICIENT_DATA
        )
        unavailable_count = sum(1 for r in feature_results if r.status == DriftStatus.UNAVAILABLE)
        stable_count = sum(1 for r in feature_results if r.status == DriftStatus.STABLE)

        drift_share = drifted_features / evaluated_features if evaluated_features > 0 else 0.0
        evaluation_coverage = evaluated_features / total_features if total_features > 0 else 0.0

        if evaluated_features == 0:
            dataset_status = (
                DriftStatus.INSUFFICIENT_DATA
                if insufficient_count > 0 and unavailable_count == 0
                else DriftStatus.UNAVAILABLE
            )
        elif evaluation_coverage < 0.5:
            dataset_status = DriftStatus.INSUFFICIENT_DATA
        elif significant_count > 0 and (drift_share >= cfg.dataset_drift_share_threshold):
            dataset_status = DriftStatus.SIGNIFICANT_DRIFT
        elif drift_share >= cfg.dataset_drift_share_threshold or significant_count > 0:
            dataset_status = DriftStatus.MODERATE_DRIFT
        else:
            dataset_status = DriftStatus.STABLE

        report = DatasetDriftReport(
            total_features=total_features,
            evaluated_features=evaluated_features,
            drifted_features=drifted_features,
            stable_features=stable_count,
            moderate_drift_count=moderate_count,
            significant_drift_count=significant_count,
            insufficient_data_count=insufficient_count,
            unavailable_features=unavailable_count,
            drift_share=drift_share,
            evaluation_coverage=evaluation_coverage,
            dataset_status=dataset_status,
            reference_quality_valid=ref_quality.is_valid,
            current_quality_valid=cur_quality.is_valid,
            quality_blocking_errors=quality_blocking_errors,
            quality_warnings=quality_warnings,
            feature_results=feature_results,
            config=cfg,
        )

        logger.info(
            "Completed dataset drift detection",
            extra={
                "context": {
                    "dataset_status": dataset_status.value,
                    "evaluated_features": evaluated_features,
                    "drifted_features": drifted_features,
                    "drift_share": drift_share,
                }
            },
        )
        return report
