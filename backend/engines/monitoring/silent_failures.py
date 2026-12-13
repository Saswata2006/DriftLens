"""Silent failure detector: confirmed high-confidence incorrect predictions."""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.monitoring import (
    FailureRecord,
    MetricStatus,
    MonitoringConfig,
    SilentFailureSummary,
)
from backend.engines.monitoring.confidence import (
    compute_predicted_class_confidence,
    encode_binary_labels,
)


def detect_silent_failures(
    df: pd.DataFrame,
    contract: DataContract,
    config: MonitoringConfig,
) -> SilentFailureSummary:
    """Identify confirmed high-confidence incorrect predictions.

    A record is counted as a confirmed high-confidence failure only when:
    1. Ground truth is available and valid,
    2. Predicted label != ground-truth label, and
    3. Predicted-class confidence >= ``config.high_confidence_threshold``.

    Unlabeled predictions are never classified as confirmed errors.
    """
    total_records = int(len(df))
    threshold = config.high_confidence_threshold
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
        return SilentFailureSummary(
            status=MetricStatus.UNAVAILABLE,
            confidence_threshold=threshold,
            total_records=total_records,
            labeled_eligible_records=0,
            high_confidence_labeled_records=0,
            high_confidence_incorrect_count=0,
            warnings=["Prediction, probability, or ground-truth column is missing."],
        )

    conf_res = compute_predicted_class_confidence(df, contract)
    gt_encoded = encode_binary_labels(df[gt_col], contract.positive_label, contract.negative_label)
    pred_encoded = encode_binary_labels(
        df[pred_col], contract.positive_label, contract.negative_label
    )
    prob_num = pd.to_numeric(df[prob_col], errors="coerce")

    eligible_mask = conf_res.valid_mask & gt_encoded.notna()
    labeled_eligible_records = int(eligible_mask.sum())

    if labeled_eligible_records == 0:
        return SilentFailureSummary(
            status=MetricStatus.UNAVAILABLE,
            confidence_threshold=threshold,
            total_records=total_records,
            labeled_eligible_records=0,
            high_confidence_labeled_records=0,
            high_confidence_incorrect_count=0,
            warnings=[
                "No labeled eligible records available; unlabeled records cannot be confirmed."
            ],
        )

    incorrect_mask = eligible_mask & (pred_encoded != gt_encoded)
    hc_mask = eligible_mask & (conf_res.confidence >= threshold)
    hc_incorrect_mask = incorrect_mask & hc_mask

    hc_labeled_count = int(hc_mask.sum())
    hc_incorrect_count = int(hc_incorrect_mask.sum())
    overall_error_rate = float(incorrect_mask.sum() / labeled_eligible_records)
    hc_coverage = float(hc_labeled_count / labeled_eligible_records)
    silent_failure_rate = float(hc_incorrect_count / labeled_eligible_records)

    warnings: list[str] = []
    if hc_labeled_count == 0:
        hc_error_rate: float | None = None
        status = MetricStatus.PARTIAL
        warnings.append(
            f"Zero labeled records met high-confidence threshold ({threshold:.2f}); "
            "high_confidence_error_rate is unavailable."
        )
    else:
        hc_error_rate = float(hc_incorrect_count / hc_labeled_count)
        status = MetricStatus.AVAILABLE

    fp_mask = hc_incorrect_mask & (pred_encoded == 1.0) & (gt_encoded == 0.0)
    fn_mask = hc_incorrect_mask & (pred_encoded == 0.0) & (gt_encoded == 1.0)
    fp_count = int(fp_mask.sum())
    fn_count = int(fn_mask.sum())

    # Deterministic sorting: confidence descending, then source row position ascending
    failure_positions = np.flatnonzero(hc_incorrect_mask.to_numpy())
    failure_rows = [
        (
            -float(conf_res.confidence.iloc[pos]),
            int(pos),
        )
        for pos in failure_positions
    ]
    failure_rows.sort()
    bounded_positions = [pos for _, pos in failure_rows[: config.max_failure_records]]

    id_col = contract.record_id_column
    has_id = bool(id_col and id_col in df.columns)

    top_failures: list[FailureRecord] = []
    for pos in bounded_positions:
        rec_id: str | None = None
        if has_id and id_col is not None:
            raw_id = df[id_col].iloc[pos]
            rec_id = None if pd.isna(raw_id) else str(raw_id)
        is_fp = bool(pred_encoded.iloc[pos] == 1.0 and gt_encoded.iloc[pos] == 0.0)
        top_failures.append(
            FailureRecord(
                record_id=rec_id,
                row_index=pos,
                predicted_label=df[pred_col].iloc[pos],
                actual_label=df[gt_col].iloc[pos],
                probability=float(prob_num.iloc[pos]),
                confidence=float(conf_res.confidence.iloc[pos]),
                error_type="false_positive" if is_fp else "false_negative",
            )
        )

    return SilentFailureSummary(
        status=status,
        confidence_threshold=threshold,
        total_records=total_records,
        labeled_eligible_records=labeled_eligible_records,
        high_confidence_labeled_records=hc_labeled_count,
        high_confidence_incorrect_count=hc_incorrect_count,
        overall_error_rate=overall_error_rate,
        high_confidence_error_rate=hc_error_rate,
        high_confidence_coverage=hc_coverage,
        silent_failure_rate=silent_failure_rate,
        false_positive_count=fp_count,
        false_negative_count=fn_count,
        top_failures=top_failures,
        failure_records_truncated=hc_incorrect_count > len(top_failures),
        omitted_failure_record_count=hc_incorrect_count - len(top_failures),
        warnings=warnings,
    )
