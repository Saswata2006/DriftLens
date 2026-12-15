"""Slice evaluation reusing Day 2 drift and Day 3 monitoring engines."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd
from scipy import stats

from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.drift import DriftConfig
from backend.app.schemas.monitoring import MetricStatus, MonitoringConfig
from backend.app.schemas.slices import (
    SliceConfig,
    SliceDefinition,
    SliceEvaluationResult,
    SlicePopulationShift,
    SliceSupportStatus,
    WilsonInterval,
)
from backend.engines.drift import DriftDetector
from backend.engines.monitoring.calibration import evaluate_calibration
from backend.engines.monitoring.comparator import compare_performance
from backend.engines.monitoring.confidence import encode_binary_labels
from backend.engines.monitoring.performance import evaluate_performance
from backend.engines.monitoring.silent_failures import detect_silent_failures
from backend.engines.slicing.definitions import apply_slice_mask


def wilson_confidence_interval(
    successes: int,
    n: int,
    confidence_level: float = 0.95,
) -> WilsonInterval | None:
    """Compute a Wilson score confidence interval for a binomial proportion.

    Note:
        Assumes i.i.d. sampling within the slice and does NOT provide
        simultaneous coverage guarantees across adaptively selected slices.
    """
    if n <= 0 or successes < 0 or successes > n:
        return None
    if not 0.5 < confidence_level < 1.0:
        raise ValueError("confidence_level must be strictly between 0.5 and 1.0.")
    z = float(stats.norm.ppf(1.0 - (1.0 - confidence_level) / 2.0))
    p_hat = successes / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p_hat + z2 / (2.0 * n)) / denom
    half_width = (z / denom) * math.sqrt((p_hat * (1.0 - p_hat) / n) + (z2 / (4.0 * n * n)))
    return WilsonInterval(
        estimate=float(p_hat),
        lower=float(max(0.0, center - half_width)),
        upper=float(min(1.0, center + half_width)),
        n=n,
        confidence_level=confidence_level,
    )


def _positive_rate(series: pd.Series, contract: DataContract) -> float | None:
    enc = encode_binary_labels(series, contract.positive_label, contract.negative_label).dropna()
    if len(enc) == 0:
        return None
    return float(enc.mean())


def evaluate_slice(
    slice_def: SliceDefinition,
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    contract: DataContract,
    slice_config: SliceConfig,
    monitoring_config: MonitoringConfig,
    *,
    overall_cur_accuracy: float | None = None,
    overall_ref_accuracy: float | None = None,
    overall_cur_f1: float | None = None,
    total_cur_errors: int | None = None,
    overall_cur_labeled_records: int | None = None,
    run_within_slice_drift: bool = False,
    drift_config: DriftConfig | None = None,
) -> SliceEvaluationResult:
    """Evaluate a single slice across reference and current datasets."""
    ref_mask = apply_slice_mask(reference_df, slice_def)
    cur_mask = apply_slice_mask(current_df, slice_def)

    ref_slice = reference_df[ref_mask]
    cur_slice = current_df[cur_mask]
    cur_comp = current_df[~cur_mask]

    ref_n_total = len(reference_df)
    cur_n_total = len(current_df)
    ref_count = int(len(ref_slice))
    cur_count = int(len(cur_slice))

    ref_share = ref_count / ref_n_total if ref_n_total > 0 else 0.0
    cur_share = cur_count / cur_n_total if cur_n_total > 0 else 0.0
    share_diff_pp = (cur_share - ref_share) * 100.0
    rel_change = ((cur_share - ref_share) / ref_share) if ref_share > 0.0 else None

    pop_shift = SlicePopulationShift(
        reference_share=float(ref_share),
        current_share=float(cur_share),
        share_diff_pp=float(share_diff_pp),
        relative_change=float(rel_change) if rel_change is not None else None,
        is_new_segment=(ref_count == 0 and cur_count > 0),
        is_disappeared_segment=(ref_count > 0 and cur_count == 0),
    )

    # Label counts
    gt_col = contract.ground_truth_column
    pred_col = contract.prediction_column
    ref_labeled = 0
    cur_labeled = 0
    if gt_col and gt_col in reference_df.columns and ref_count > 0:
        ref_labeled = int(
            encode_binary_labels(
                ref_slice[gt_col], contract.positive_label, contract.negative_label
            )
            .notna()
            .sum()
        )
    if gt_col and gt_col in current_df.columns and cur_count > 0:
        cur_labeled = int(
            encode_binary_labels(
                cur_slice[gt_col], contract.positive_label, contract.negative_label
            )
            .notna()
            .sum()
        )

    ref_cov = round((ref_labeled / ref_count) * 100.0, 4) if ref_count > 0 else 0.0
    cur_cov = round((cur_labeled / cur_count) * 100.0, 4) if cur_count > 0 else 0.0

    ref_act_pos = (
        _positive_rate(ref_slice[gt_col], contract)
        if gt_col and gt_col in ref_slice.columns
        else None
    )
    cur_act_pos = (
        _positive_rate(cur_slice[gt_col], contract)
        if gt_col and gt_col in cur_slice.columns
        else None
    )
    ref_pred_pos = (
        _positive_rate(ref_slice[pred_col], contract)
        if pred_col and pred_col in ref_slice.columns
        else None
    )
    cur_pred_pos = (
        _positive_rate(cur_slice[pred_col], contract)
        if pred_col and pred_col in cur_slice.columns
        else None
    )

    # Reuse Day 3 evaluators with min_labeled_samples=2 so metrics are returned
    # when >= 2 labeled rows exist, while support_status gates ranking/alerts.
    slice_mon_cfg = monitoring_config.model_copy(update={"min_labeled_samples": 2})

    ref_perf, ref_cm = evaluate_performance(ref_slice, contract, slice_mon_cfg)
    cur_perf, cur_cm = evaluate_performance(cur_slice, contract, slice_mon_cfg)
    ref_cal = evaluate_calibration(ref_slice, contract, slice_mon_cfg)
    cur_cal = evaluate_calibration(cur_slice, contract, slice_mon_cfg)
    cur_sf = detect_silent_failures(cur_slice, contract, slice_mon_cfg)
    comp = compare_performance(ref_perf, cur_perf, ref_cal, cur_cal, slice_mon_cfg)

    # Determine SliceSupportStatus
    warnings: list[str] = []
    if ref_count < slice_config.min_slice_records:
        support_status = SliceSupportStatus.INSUFFICIENT_REFERENCE_SUPPORT
        warnings.append(
            f"Reference slice support ({ref_count}) < "
            f"min_slice_records ({slice_config.min_slice_records})."
        )
    elif cur_count < slice_config.min_slice_records:
        support_status = SliceSupportStatus.INSUFFICIENT_CURRENT_SUPPORT
        warnings.append(
            f"Current slice support ({cur_count}) < "
            f"min_slice_records ({slice_config.min_slice_records})."
        )
    elif (
        cur_labeled < slice_config.min_labeled_slice_records
        or ref_labeled < slice_config.min_labeled_slice_records
    ):
        support_status = SliceSupportStatus.INSUFFICIENT_GROUND_TRUTH
        warnings.append(
            f"Labeled slice support (ref={ref_labeled}, cur={cur_labeled}) < "
            f"min_labeled_slice_records ({slice_config.min_labeled_slice_records})."
        )
    elif cur_cm is not None and (
        (cur_cm.tp + cur_cm.fn) < slice_config.min_class_observations
        or (cur_cm.tn + cur_cm.fp) < slice_config.min_class_observations
    ):
        support_status = SliceSupportStatus.INSUFFICIENT_CLASS_SUPPORT
        warnings.append(
            f"Actual class support in current slice (pos={cur_cm.tp + cur_cm.fn}, "
            f"neg={cur_cm.tn + cur_cm.fp}) < min_class_observations "
            f"({slice_config.min_class_observations})."
        )
    else:
        support_status = SliceSupportStatus.SUPPORTED

    # Overall and complement gaps
    overall_acc_gap = (
        (cur_perf.accuracy - overall_cur_accuracy)
        if (cur_perf.accuracy is not None and overall_cur_accuracy is not None)
        else None
    )
    reference_overall_acc_gap = (
        (ref_perf.accuracy - overall_ref_accuracy)
        if (ref_perf.accuracy is not None and overall_ref_accuracy is not None)
        else None
    )
    overall_f1_gap = (
        (cur_perf.f1_score - overall_cur_f1)
        if (cur_perf.f1_score is not None and overall_cur_f1 is not None)
        else None
    )

    comp_acc_gap: float | None = None
    comp_f1_gap: float | None = None
    complement_labeled = 0
    if gt_col and gt_col in cur_comp.columns:
        complement_labeled = int(
            encode_binary_labels(cur_comp[gt_col], contract.positive_label, contract.negative_label)
            .notna()
            .sum()
        )
    if (
        len(cur_comp) >= slice_config.min_slice_records
        and complement_labeled >= slice_config.min_labeled_slice_records
    ):
        comp_perf, _ = evaluate_performance(cur_comp, contract, slice_mon_cfg)
        if cur_perf.accuracy is not None and comp_perf.accuracy is not None:
            comp_acc_gap = float(cur_perf.accuracy - comp_perf.accuracy)
        if cur_perf.f1_score is not None and comp_perf.f1_score is not None:
            comp_f1_gap = float(cur_perf.f1_score - comp_perf.f1_score)
    else:
        warnings.append(
            "Slice-versus-complement comparison unavailable: complement record or "
            "labeled support is below the configured minimum."
        )

    # Wilson confidence intervals for current accuracy and error rate
    wilson_acc: WilsonInterval | None = None
    wilson_err: WilsonInterval | None = None
    error_contrib: float | None = None
    if cur_cm is not None and cur_cm.eligible_count > 0:
        correct_count = cur_cm.tp + cur_cm.tn
        error_count = cur_cm.fp + cur_cm.fn
        wilson_acc = wilson_confidence_interval(
            correct_count, cur_cm.eligible_count, slice_config.wilson_confidence_level
        )
        wilson_err = wilson_confidence_interval(
            error_count, cur_cm.eligible_count, slice_config.wilson_confidence_level
        )
        if total_cur_errors is not None and total_cur_errors > 0:
            error_contrib = float(error_count / total_cur_errors)

    # Optional bounded within-slice input drift (excluding slice-defining feature)
    within_drift_summary: dict[str, Any] | None = None
    if (
        run_within_slice_drift
        and ref_count >= slice_config.min_slice_records
        and cur_count >= slice_config.min_slice_records
    ):
        excl = set(slice_def.feature_names)
        sub_num = [f for f in contract.numerical_features if f not in excl]
        sub_cat = [f for f in contract.categorical_features if f not in excl]
        if sub_num or sub_cat:
            sub_contract = contract.model_copy(
                update={"numerical_features": sub_num, "categorical_features": sub_cat}
            )
            sub_drift = DriftDetector().detect(
                ref_slice, cur_slice, sub_contract, config=drift_config
            )
            within_drift_summary = {
                "dataset_status": sub_drift.dataset_status.value,
                "evaluated_features": sub_drift.evaluated_features,
                "drifted_features": sub_drift.drifted_features,
                "drifted_feature_names": [
                    r.feature_name for r in sub_drift.feature_results if r.drift_detected
                ],
            }

    limitations = [
        "Exploratory slice metrics are descriptive and do not establish causal root cause "
        "or proof of discrimination.",
        "Slices may overlap; error_contribution_share values must not be summed across slices.",
        "Wilson intervals assume suitable sampling and do not provide simultaneous "
        "guarantees across all slices.",
    ]

    return SliceEvaluationResult(
        slice_def=slice_def,
        support_status=support_status,
        reference_total_records=ref_count,
        current_total_records=cur_count,
        reference_labeled_records=ref_labeled,
        current_labeled_records=cur_labeled,
        current_labeled_population_share=(
            cur_labeled / overall_cur_labeled_records
            if overall_cur_labeled_records is not None and overall_cur_labeled_records > 0
            else None
        ),
        reference_label_coverage_pct=ref_cov,
        current_label_coverage_pct=cur_cov,
        population_shift=pop_shift,
        reference_actual_positive_rate=ref_act_pos,
        current_actual_positive_rate=cur_act_pos,
        reference_predicted_positive_rate=ref_pred_pos,
        current_predicted_positive_rate=cur_pred_pos,
        reference_performance=ref_perf if ref_perf.status != MetricStatus.UNAVAILABLE else None,
        current_performance=cur_perf if cur_perf.status != MetricStatus.UNAVAILABLE else None,
        reference_confusion_matrix=ref_cm,
        current_confusion_matrix=cur_cm,
        reference_calibration=ref_cal if ref_cal.status != MetricStatus.UNAVAILABLE else None,
        current_calibration=cur_cal if cur_cal.status != MetricStatus.UNAVAILABLE else None,
        current_silent_failures=cur_sf if cur_sf.status != MetricStatus.UNAVAILABLE else None,
        performance_comparison=comp if comp.status != MetricStatus.UNAVAILABLE else None,
        overall_accuracy_gap=overall_acc_gap,
        reference_overall_accuracy_gap=reference_overall_acc_gap,
        complement_accuracy_gap=comp_acc_gap,
        overall_f1_gap=overall_f1_gap,
        complement_f1_gap=comp_f1_gap,
        wilson_accuracy=wilson_acc,
        wilson_error_rate=wilson_err,
        error_contribution_share=error_contrib,
        within_slice_drift_summary=within_drift_summary,
        warnings=warnings,
        limitations=limitations,
    )
