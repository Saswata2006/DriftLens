"""Positive-class probability calibration engine (ECE, MCE, reliability bins)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.monitoring import (
    CalibrationBin,
    CalibrationResult,
    MetricStatus,
    MonitoringConfig,
)
from backend.engines.monitoring.confidence import encode_binary_labels
from backend.engines.monitoring.performance import compute_binary_log_loss, compute_brier_score


def evaluate_calibration(
    df: pd.DataFrame,
    contract: DataContract,
    config: MonitoringConfig,
) -> CalibrationResult:
    """Evaluate positive-class probability calibration using equal-width bins in ``[0, 1]``.

    Note:
        This evaluates calibration of the positive-class probability ``P(y = 1)``
        rather than predicted-class confidence ``P(y = y_hat)``. Empty bins retain
        ``mean_predicted_probability = None``, ``observed_positive_frequency = None``,
        and ``absolute_gap = None`` (never substituted with zero).
    """
    prob_col = contract.probability_column
    gt_col = contract.ground_truth_column
    num_bins = config.calibration_bins

    if not prob_col or not gt_col or prob_col not in df.columns or gt_col not in df.columns:
        return CalibrationResult(
            status=MetricStatus.UNAVAILABLE,
            eligible_count=0,
            num_bins=num_bins,
            warnings=["Probability or ground-truth column is not configured or missing."],
        )

    gt_encoded = encode_binary_labels(df[gt_col], contract.positive_label, contract.negative_label)
    prob_num = pd.to_numeric(df[prob_col], errors="coerce")
    prob_valid = prob_num.notna() & np.isfinite(prob_num) & (prob_num >= 0.0) & (prob_num <= 1.0)
    eligible_mask = gt_encoded.notna() & prob_valid
    eligible_count = int(eligible_mask.sum())

    if eligible_count == 0:
        return CalibrationResult(
            status=MetricStatus.UNAVAILABLE,
            eligible_count=0,
            num_bins=num_bins,
            warnings=["No eligible labeled records available for calibration analysis."],
        )

    if eligible_count < config.min_labeled_samples:
        return CalibrationResult(
            status=MetricStatus.INSUFFICIENT_DATA,
            eligible_count=eligible_count,
            num_bins=num_bins,
            warnings=[
                f"Eligible labeled count ({eligible_count}) is below "
                f"min_labeled_samples ({config.min_labeled_samples})."
            ],
        )

    y_true = gt_encoded[eligible_mask].to_numpy(dtype=np.float64)
    y_prob = prob_num[eligible_mask].to_numpy(dtype=np.float64)

    edges = np.linspace(0.0, 1.0, num_bins + 1)
    bins: list[CalibrationBin] = []
    ece = 0.0
    mce = 0.0
    empty_bin_count = 0

    for idx in range(num_bins):
        low = float(edges[idx])
        high = float(edges[idx + 1])
        if idx < num_bins - 1:
            in_bin = (y_prob >= low) & (y_prob < high)
        else:
            # Include 1.0 in the final bin
            in_bin = (y_prob >= low) & (y_prob <= high)

        count = int(np.sum(in_bin))
        if count == 0:
            empty_bin_count += 1
            bins.append(
                CalibrationBin(
                    bin_index=idx,
                    lower_bound=low,
                    upper_bound=high,
                    count=0,
                    mean_predicted_probability=None,
                    observed_positive_frequency=None,
                    absolute_gap=None,
                )
            )
            continue

        mean_p = float(np.mean(y_prob[in_bin]))
        obs_freq = float(np.mean(y_true[in_bin]))
        gap = abs(obs_freq - mean_p)
        ece += (count / eligible_count) * gap
        mce = max(mce, gap)

        bins.append(
            CalibrationBin(
                bin_index=idx,
                lower_bound=low,
                upper_bound=high,
                count=count,
                mean_predicted_probability=mean_p,
                observed_positive_frequency=obs_freq,
                absolute_gap=gap,
            )
        )

    warnings: list[str] = []
    if empty_bin_count > 0:
        warnings.append(f"{empty_bin_count} of {num_bins} calibration bins are empty.")
    max_gap_bin = max(
        (item for item in bins if item.absolute_gap is not None), key=lambda item: item.absolute_gap
    )
    if max_gap_bin.count < 30:
        warnings.append(
            f"MCE comes from calibration bin {max_gap_bin.bin_index} with only "
            f"{max_gap_bin.count} observations; this maximum is sensitive to sampling noise."
        )

    return CalibrationResult(
        status=MetricStatus.AVAILABLE,
        eligible_count=eligible_count,
        num_bins=num_bins,
        brier_score=compute_brier_score(y_true, y_prob),
        log_loss=compute_binary_log_loss(y_true, y_prob, eps=config.log_loss_eps),
        ece=float(ece),
        mce=float(mce),
        mean_predicted_probability=float(np.mean(y_prob)),
        observed_positive_frequency=float(np.mean(y_true)),
        bins=bins,
        warnings=warnings,
    )
