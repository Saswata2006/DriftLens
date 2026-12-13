"""Binary classification performance and confusion matrix engine."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.monitoring import (
    ConfusionMatrixResult,
    MetricStatus,
    MonitoringConfig,
    PerformanceMetricsResult,
)
from backend.engines.monitoring.confidence import encode_binary_labels


def compute_binary_log_loss(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    *,
    eps: float = 1e-15,
) -> float:
    """Compute binary cross-entropy with explicit ``[eps, 1 - eps]`` clipping."""
    clipped = np.clip(y_prob, eps, 1.0 - eps)
    losses = -(y_true * np.log(clipped) + (1.0 - y_true) * np.log(1.0 - clipped))
    return float(np.mean(losses))


def compute_brier_score(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    """Compute Brier score ``mean((p - y)^2)`` for positive-class probabilities."""
    return float(np.mean((y_prob - y_true) ** 2))


def evaluate_performance(
    df: pd.DataFrame,
    contract: DataContract,
    config: MonitoringConfig,
) -> tuple[PerformanceMetricsResult, ConfusionMatrixResult | None]:
    """Evaluate binary classification metrics and confusion matrix on eligible labeled rows.

    Returns ``None`` for genuinely undefined metrics (e.g., precision when
    ``TP + FP == 0``, ROC-AUC when only one actual class is present) rather
    than substituting misleading zeros.
    """
    total_count = int(len(df))
    pred_col = contract.prediction_column
    prob_col = contract.probability_column
    gt_col = contract.ground_truth_column

    if (
        not pred_col
        or not prob_col
        or not gt_col
        or pred_col not in df.columns
        or prob_col not in df.columns
        or gt_col not in df.columns
    ):
        return (
            PerformanceMetricsResult(
                status=MetricStatus.UNAVAILABLE,
                total_count=total_count,
                eligible_count=0,
                label_coverage_pct=0.0,
                warnings=["Required prediction, probability, or ground-truth column is missing."],
            ),
            None,
        )

    gt_encoded = encode_binary_labels(df[gt_col], contract.positive_label, contract.negative_label)
    pred_encoded = encode_binary_labels(
        df[pred_col], contract.positive_label, contract.negative_label
    )
    prob_num = pd.to_numeric(df[prob_col], errors="coerce")
    prob_valid = prob_num.notna() & np.isfinite(prob_num) & (prob_num >= 0.0) & (prob_num <= 1.0)

    eligible_mask = gt_encoded.notna() & pred_encoded.notna() & prob_valid
    eligible_count = int(eligible_mask.sum())
    labeled_count = int(gt_encoded.notna().sum())
    coverage_pct = round((labeled_count / total_count) * 100.0, 4) if total_count > 0 else 0.0

    warnings: list[str] = []
    if eligible_count == 0:
        return (
            PerformanceMetricsResult(
                status=MetricStatus.UNAVAILABLE,
                total_count=total_count,
                eligible_count=0,
                label_coverage_pct=coverage_pct,
                warnings=["No eligible labeled records available for performance evaluation."],
            ),
            None,
        )

    if eligible_count < config.min_labeled_samples:
        warnings.append(
            f"Eligible labeled count ({eligible_count}) is below "
            f"min_labeled_samples ({config.min_labeled_samples})."
        )
        return (
            PerformanceMetricsResult(
                status=MetricStatus.INSUFFICIENT_DATA,
                total_count=total_count,
                eligible_count=eligible_count,
                label_coverage_pct=coverage_pct,
                warnings=warnings,
            ),
            None,
        )

    y_true = gt_encoded[eligible_mask].to_numpy(dtype=int)
    y_pred = pred_encoded[eligible_mask].to_numpy(dtype=int)
    y_prob = prob_num[eligible_mask].to_numpy(dtype=np.float64)

    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))

    row0_sum = tn + fp
    row1_sum = fn + tp
    norm_matrix: list[list[float | None]] = [
        [tn / row0_sum if row0_sum > 0 else None, fp / row0_sum if row0_sum > 0 else None],
        [fn / row1_sum if row1_sum > 0 else None, tp / row1_sum if row1_sum > 0 else None],
    ]
    cm = ConfusionMatrixResult(
        labels=[contract.negative_label, contract.positive_label],
        eligible_count=eligible_count,
        tn=tn,
        fp=fp,
        fn=fn,
        tp=tp,
        raw_matrix=[[tn, fp], [fn, tp]],
        normalized_matrix=norm_matrix,
    )

    unavailable_reasons: dict[str, str] = {}

    accuracy = float((tp + tn) / eligible_count)

    precision: float | None = None
    if tp + fp > 0:
        precision = float(tp / (tp + fp))
    else:
        unavailable_reasons["precision"] = "No predicted positives (TP + FP == 0)."

    recall: float | None = None
    if tp + fn > 0:
        recall = float(tp / (tp + fn))
    else:
        unavailable_reasons["recall"] = "No actual positives (TP + FN == 0)."

    specificity: float | None = None
    if tn + fp > 0:
        specificity = float(tn / (tn + fp))
    else:
        unavailable_reasons["specificity"] = "No actual negatives (TN + FP == 0)."

    balanced_accuracy: float | None = None
    if recall is not None and specificity is not None:
        balanced_accuracy = float(0.5 * (recall + specificity))
    else:
        unavailable_reasons["balanced_accuracy"] = (
            "Requires both positive and negative actual classes."
        )

    f1_score: float | None = None
    if (2 * tp + fp + fn) > 0 and precision is not None and recall is not None:
        f1_score = float((2 * tp) / (2 * tp + fp + fn))
    else:
        unavailable_reasons["f1_score"] = "Undefined when TP + FP == 0 or TP + FN == 0."

    mcc: float | None = None
    mcc_denom_sq = float((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    if mcc_denom_sq > 0.0:
        mcc = float(((tp * tn) - (fp * fn)) / math.sqrt(mcc_denom_sq))
    else:
        unavailable_reasons["mcc"] = "Denominator is zero (single-class actuals or predictions)."

    unique_actuals = np.unique(y_true)
    roc_auc: float | None = None
    avg_precision: float | None = None
    if len(unique_actuals) >= 2:
        roc_auc = float(roc_auc_score(y_true, y_prob))
        avg_precision = float(average_precision_score(y_true, y_prob))
    else:
        reason = "Requires both positive and negative actual classes."
        unavailable_reasons["roc_auc"] = reason
        unavailable_reasons["average_precision"] = reason
        warnings.append("Single actual class present; ROC-AUC and Average Precision unavailable.")

    brier = compute_brier_score(y_true.astype(np.float64), y_prob)
    logloss = compute_binary_log_loss(y_true.astype(np.float64), y_prob, eps=config.log_loss_eps)

    status = MetricStatus.PARTIAL if unavailable_reasons else MetricStatus.AVAILABLE
    return (
        PerformanceMetricsResult(
            status=status,
            total_count=total_count,
            eligible_count=eligible_count,
            label_coverage_pct=coverage_pct,
            accuracy=accuracy,
            balanced_accuracy=balanced_accuracy,
            precision=precision,
            recall=recall,
            specificity=specificity,
            f1_score=f1_score,
            mcc=mcc,
            roc_auc=roc_auc,
            average_precision=avg_precision,
            brier_score=brier,
            log_loss=logloss,
            unavailable_reasons=unavailable_reasons,
            warnings=warnings,
        ),
        cm,
    )
