"""Model-output drift: predicted class, positive-class probability, and confidence."""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.monitoring import (
    ContinuousOutputDriftResult,
    MetricStatus,
    MonitoringConfig,
    OutputDistributionSummary,
    PredictionDriftResult,
)
from backend.engines.drift.categorical import evaluate_categorical_feature
from backend.engines.drift.correction import benjamini_hochberg
from backend.engines.drift.numerical import evaluate_numerical_feature
from backend.engines.monitoring.confidence import (
    compute_predicted_class_confidence,
    encode_binary_labels,
)


def _summarize_continuous_output(
    values: np.ndarray,
    *,
    missing_count: int,
    high_conf_threshold: float,
    low_conf_threshold: float,
    is_confidence: bool,
) -> OutputDistributionSummary:
    """Compute distribution summary statistics for probability or confidence."""
    count = int(len(values))
    if count == 0:
        return OutputDistributionSummary(count=0, missing_count=missing_count)

    q10, q25, median, q75, q90 = np.quantile(values, [0.10, 0.25, 0.50, 0.75, 0.90])
    high_freq: float | None = None
    low_freq: float | None = None
    if is_confidence:
        high_freq = float(np.mean(values >= high_conf_threshold))
        low_freq = float(np.mean(values < low_conf_threshold))

    return OutputDistributionSummary(
        count=count,
        missing_count=missing_count,
        mean=float(np.mean(values)),
        std=float(np.std(values)),
        min=float(np.min(values)),
        q10=float(q10),
        q25=float(q25),
        median=float(median),
        q75=float(q75),
        q90=float(q90),
        max=float(np.max(values)),
        high_confidence_frequency=high_freq,
        low_confidence_frequency=low_freq,
    )


def evaluate_model_output_drift(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    contract: DataContract,
    config: MonitoringConfig,
) -> tuple[
    PredictionDriftResult,
    ContinuousOutputDriftResult,
    ContinuousOutputDriftResult,
]:
    """Evaluate drift in predicted labels, positive-class probabilities, and confidence.

    Applies Benjamini-Hochberg FDR correction across the 3-test model-output
    family ``{prediction, probability, confidence}``. Model-output drift is
    kept distinct from input-feature drift and does not by itself confirm
    performance degradation.
    """
    pred_col = contract.prediction_column
    prob_col = contract.probability_column

    if (
        not pred_col
        or not prob_col
        or pred_col not in reference_df.columns
        or pred_col not in current_df.columns
        or prob_col not in reference_df.columns
        or prob_col not in current_df.columns
    ):
        unavail_pred = PredictionDriftResult(
            status=MetricStatus.UNAVAILABLE,
            warnings=["Prediction or probability column is not configured or missing."],
        )
        unavail_prob = ContinuousOutputDriftResult(
            output_name="probability",
            status=MetricStatus.UNAVAILABLE,
            warnings=["Probability column is not configured or missing."],
        )
        unavail_conf = ContinuousOutputDriftResult(
            output_name="confidence",
            status=MetricStatus.UNAVAILABLE,
            warnings=["Prediction or probability column is not configured or missing."],
        )
        return unavail_pred, unavail_prob, unavail_conf

    # 1. Predicted class distribution
    ref_pred_enc = encode_binary_labels(
        reference_df[pred_col], contract.positive_label, contract.negative_label
    )
    cur_pred_enc = encode_binary_labels(
        current_df[pred_col], contract.positive_label, contract.negative_label
    )
    pred_out = evaluate_categorical_feature(
        ref_pred_enc.dropna().astype(int).astype(str),
        cur_pred_enc.dropna().astype(int).astype(str),
        smoothing_epsilon=config.output_smoothing_epsilon,
        min_samples=config.min_output_samples,
    )

    # 2. Positive-class probability distribution
    ref_prob = pd.to_numeric(reference_df[prob_col], errors="coerce")
    cur_prob = pd.to_numeric(current_df[prob_col], errors="coerce")
    ref_prob_valid = ref_prob[(ref_prob >= 0.0) & (ref_prob <= 1.0)]
    cur_prob_valid = cur_prob[(cur_prob >= 0.0) & (cur_prob <= 1.0)]

    prob_out = evaluate_numerical_feature(
        ref_prob_valid,
        cur_prob_valid,
        num_bins=config.output_drift_bins,
        smoothing_epsilon=config.output_smoothing_epsilon,
        min_samples=config.min_output_samples,
    )

    # 3. Predicted-class confidence distribution
    ref_conf_res = compute_predicted_class_confidence(reference_df, contract)
    cur_conf_res = compute_predicted_class_confidence(current_df, contract)
    conf_out = evaluate_numerical_feature(
        ref_conf_res.confidence.dropna(),
        cur_conf_res.confidence.dropna(),
        num_bins=config.output_drift_bins,
        smoothing_epsilon=config.output_smoothing_epsilon,
        min_samples=config.min_output_samples,
    )

    # Multiple testing correction across model-output family
    adj_p = benjamini_hochberg(
        {
            "prediction": pred_out.chi2_p_value if pred_out.computation_available else None,
            "probability": prob_out.ks_p_value if prob_out.computation_available else None,
            "confidence": conf_out.ks_p_value if conf_out.computation_available else None,
        }
    )

    # Build PredictionDriftResult
    if not pred_out.computation_available:
        pred_result = PredictionDriftResult(
            status=MetricStatus.INSUFFICIENT_DATA,
            reference_count=pred_out.reference_count,
            current_count=pred_out.current_count,
            warnings=pred_out.warnings,
        )
    else:
        ref_pos_rate = float((ref_pred_enc.dropna() == 1.0).mean())
        cur_pos_rate = float((cur_pred_enc.dropna() == 1.0).mean())
        pred_psi = float(pred_out.psi or 0.0)
        pred_js = float(pred_out.jensen_shannon_distance or 0.0)
        pred_drift = pred_psi >= config.output_psi_moderate or pred_js >= config.output_js_moderate
        pred_result = PredictionDriftResult(
            status=MetricStatus.AVAILABLE,
            reference_count=pred_out.reference_count,
            current_count=pred_out.current_count,
            reference_positive_rate=ref_pos_rate,
            current_positive_rate=cur_pos_rate,
            positive_rate_diff=cur_pos_rate - ref_pos_rate,
            psi=pred_psi,
            jensen_shannon_distance=pred_js,
            chi2_statistic=pred_out.chi2_statistic,
            raw_p_value=pred_out.chi2_p_value,
            adjusted_p_value=adj_p["prediction"],
            drift_detected=pred_drift,
            warnings=pred_out.warnings,
        )

    # Build Probability & Confidence DriftResults
    prob_summary_ref = _summarize_continuous_output(
        ref_prob_valid.to_numpy(dtype=np.float64),
        missing_count=int(reference_df[prob_col].isna().sum()),
        high_conf_threshold=config.high_confidence_threshold,
        low_conf_threshold=config.low_confidence_threshold,
        is_confidence=False,
    )
    prob_summary_cur = _summarize_continuous_output(
        cur_prob_valid.to_numpy(dtype=np.float64),
        missing_count=int(current_df[prob_col].isna().sum()),
        high_conf_threshold=config.high_confidence_threshold,
        low_conf_threshold=config.low_confidence_threshold,
        is_confidence=False,
    )
    if not prob_out.computation_available:
        prob_result = ContinuousOutputDriftResult(
            output_name="probability",
            status=MetricStatus.INSUFFICIENT_DATA,
            reference_count=prob_out.reference_count,
            current_count=prob_out.current_count,
            reference_summary=prob_summary_ref,
            current_summary=prob_summary_cur,
            warnings=prob_out.warnings,
        )
    else:
        prob_psi = float(prob_out.psi or 0.0)
        prob_js = float(prob_out.jensen_shannon_distance or 0.0)
        prob_result = ContinuousOutputDriftResult(
            output_name="probability",
            status=MetricStatus.AVAILABLE,
            reference_count=prob_out.reference_count,
            current_count=prob_out.current_count,
            ks_statistic=prob_out.ks_statistic,
            raw_p_value=prob_out.ks_p_value,
            adjusted_p_value=adj_p["probability"],
            psi=prob_psi,
            wasserstein_distance=prob_out.wasserstein_distance,
            jensen_shannon_distance=prob_js,
            drift_detected=(
                prob_psi >= config.output_psi_moderate or prob_js >= config.output_js_moderate
            ),
            reference_summary=prob_summary_ref,
            current_summary=prob_summary_cur,
            warnings=prob_out.warnings,
        )

    conf_summary_ref = _summarize_continuous_output(
        ref_conf_res.confidence.dropna().to_numpy(dtype=np.float64),
        missing_count=ref_conf_res.missing_count,
        high_conf_threshold=config.high_confidence_threshold,
        low_conf_threshold=config.low_confidence_threshold,
        is_confidence=True,
    )
    conf_summary_cur = _summarize_continuous_output(
        cur_conf_res.confidence.dropna().to_numpy(dtype=np.float64),
        missing_count=cur_conf_res.missing_count,
        high_conf_threshold=config.high_confidence_threshold,
        low_conf_threshold=config.low_confidence_threshold,
        is_confidence=True,
    )
    if not conf_out.computation_available:
        conf_result = ContinuousOutputDriftResult(
            output_name="confidence",
            status=MetricStatus.INSUFFICIENT_DATA,
            reference_count=conf_out.reference_count,
            current_count=conf_out.current_count,
            reference_summary=conf_summary_ref,
            current_summary=conf_summary_cur,
            warnings=conf_out.warnings,
        )
    else:
        conf_psi = float(conf_out.psi or 0.0)
        conf_js = float(conf_out.jensen_shannon_distance or 0.0)
        conf_result = ContinuousOutputDriftResult(
            output_name="confidence",
            status=MetricStatus.AVAILABLE,
            reference_count=conf_out.reference_count,
            current_count=conf_out.current_count,
            ks_statistic=conf_out.ks_statistic,
            raw_p_value=conf_out.ks_p_value,
            adjusted_p_value=adj_p["confidence"],
            psi=conf_psi,
            wasserstein_distance=conf_out.wasserstein_distance,
            jensen_shannon_distance=conf_js,
            drift_detected=(
                conf_psi >= config.output_psi_moderate or conf_js >= config.output_js_moderate
            ),
            reference_summary=conf_summary_ref,
            current_summary=conf_summary_cur,
            warnings=conf_out.warnings,
        )

    return pred_result, prob_result, conf_result
