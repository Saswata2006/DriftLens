"""Reference-versus-current performance and calibration comparator."""

from __future__ import annotations

from typing import Literal

from backend.app.schemas.monitoring import (
    CalibrationResult,
    DegradationStatus,
    MetricComparison,
    MetricStatus,
    MonitoringConfig,
    PerformanceComparisonSummary,
    PerformanceMetricsResult,
)

METRIC_DIRECTIONS: dict[str, Literal["higher_is_better", "lower_is_better"]] = {
    "accuracy": "higher_is_better",
    "balanced_accuracy": "higher_is_better",
    "precision": "higher_is_better",
    "recall": "higher_is_better",
    "specificity": "higher_is_better",
    "f1_score": "higher_is_better",
    "mcc": "higher_is_better",
    "roc_auc": "higher_is_better",
    "average_precision": "higher_is_better",
    "brier_score": "lower_is_better",
    "log_loss": "lower_is_better",
    "ece": "lower_is_better",
    "mce": "lower_is_better",
}


def compare_performance(
    ref_perf: PerformanceMetricsResult,
    cur_perf: PerformanceMetricsResult,
    ref_cal: CalibrationResult | None,
    cur_cal: CalibrationResult | None,
    config: MonitoringConfig,
) -> PerformanceComparisonSummary:
    """Compare reference and current performance and calibration metrics.

    Note:
        Degradation status reflects heuristic tolerance comparisons rather
        than formal hypothesis tests of concept drift.
    """
    comparability_warnings: list[str] = []
    cov_diff = abs(cur_perf.label_coverage_pct - ref_perf.label_coverage_pct)
    if cov_diff >= config.label_coverage_warning_diff:
        comparability_warnings.append(
            f"Label coverage differs substantially between reference "
            f"({ref_perf.label_coverage_pct:.1f}%) and current "
            f"({cur_perf.label_coverage_pct:.1f}%); "
            "labeled subsets may not be comparable."
        )
    if 0.0 < cur_perf.label_coverage_pct < config.min_label_coverage_pct_warning:
        comparability_warnings.append(
            f"Current label coverage ({cur_perf.label_coverage_pct:.1f}%) is below "
            f"{config.min_label_coverage_pct_warning:.1f}%; "
            "labeled records may not represent the full batch."
        )
    if 0.0 < ref_perf.label_coverage_pct < config.min_label_coverage_pct_warning:
        comparability_warnings.append(
            f"Reference label coverage ({ref_perf.label_coverage_pct:.1f}%) is below "
            f"{config.min_label_coverage_pct_warning:.1f}%."
        )

    unavail = (MetricStatus.UNAVAILABLE, MetricStatus.INSUFFICIENT_DATA)
    if ref_perf.status in unavail or cur_perf.status in unavail:
        return PerformanceComparisonSummary(
            status=MetricStatus.UNAVAILABLE,
            reference_eligible_count=ref_perf.eligible_count,
            current_eligible_count=cur_perf.eligible_count,
            reference_coverage_pct=ref_perf.label_coverage_pct,
            current_coverage_pct=cur_perf.label_coverage_pct,
            comparability_warnings=comparability_warnings,
            comparisons=[],
        )

    comparisons: list[MetricComparison] = []
    for metric_name, direction in METRIC_DIRECTIONS.items():
        tolerance = config.tolerance_for(metric_name)
        if metric_name in ("ece", "mce"):
            ref_val = getattr(ref_cal, metric_name, None) if ref_cal is not None else None
            cur_val = getattr(cur_cal, metric_name, None) if cur_cal is not None else None
        else:
            ref_val = getattr(ref_perf, metric_name, None)
            cur_val = getattr(cur_perf, metric_name, None)

        limitations: list[str] = [
            "Heuristic tolerance check only; does not establish "
            "statistical significance or concept drift."
        ]

        if ref_val is None or cur_val is None:
            comparisons.append(
                MetricComparison(
                    metric_name=metric_name,
                    reference_value=ref_val,
                    current_value=cur_val,
                    absolute_change=None,
                    relative_change=None,
                    expected_direction=direction,
                    degradation_status=DegradationStatus.UNAVAILABLE,
                    tolerance=tolerance,
                    limitations=limitations,
                )
            )
            continue

        abs_change = float(cur_val - ref_val)
        if metric_name == "mcc" or abs(ref_val) < 1e-6:
            rel_change: float | None = None
            limitations.append(
                "Relative change omitted for signed MCC or near-zero reference value."
            )
        else:
            rel_change = float(abs_change / abs(ref_val))

        if direction == "higher_is_better":
            if abs_change < -tolerance:
                deg_status = DegradationStatus.DEGRADED
            elif abs_change > tolerance:
                deg_status = DegradationStatus.IMPROVED
            else:
                deg_status = DegradationStatus.STABLE
        else:  # lower_is_better
            if abs_change > tolerance:
                deg_status = DegradationStatus.DEGRADED
            elif abs_change < -tolerance:
                deg_status = DegradationStatus.IMPROVED
            else:
                deg_status = DegradationStatus.STABLE

        comparisons.append(
            MetricComparison(
                metric_name=metric_name,
                reference_value=float(ref_val),
                current_value=float(cur_val),
                absolute_change=abs_change,
                relative_change=rel_change,
                expected_direction=direction,
                degradation_status=deg_status,
                tolerance=tolerance,
                limitations=limitations,
            )
        )

    return PerformanceComparisonSummary(
        status=MetricStatus.AVAILABLE,
        reference_eligible_count=ref_perf.eligible_count,
        current_eligible_count=cur_perf.eligible_count,
        reference_coverage_pct=ref_perf.label_coverage_pct,
        current_coverage_pct=cur_perf.label_coverage_pct,
        comparability_warnings=comparability_warnings,
        comparisons=comparisons,
    )
