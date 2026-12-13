"""Pydantic schemas for Day 3 model performance, calibration, and silent failure monitoring."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.schemas.data_contract import LabelValue, MonitoringMode


class MetricStatus(StrEnum):
    """Availability and computation status for monitoring components."""

    AVAILABLE = "available"
    PARTIAL = "partial"
    INSUFFICIENT_DATA = "insufficient_data"
    UNAVAILABLE = "unavailable"
    BLOCKED_BY_QUALITY = "blocked_by_quality"


class DegradationStatus(StrEnum):
    """Heuristic comparison status between reference and current metrics."""

    IMPROVED = "improved"
    STABLE = "stable"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


DEFAULT_DEGRADATION_TOLERANCES: dict[str, float] = {
    "accuracy": 0.03,
    "balanced_accuracy": 0.03,
    "precision": 0.05,
    "recall": 0.05,
    "specificity": 0.05,
    "f1_score": 0.04,
    "mcc": 0.05,
    "roc_auc": 0.03,
    "average_precision": 0.04,
    "brier_score": 0.02,
    "log_loss": 0.05,
    "ece": 0.03,
    "mce": 0.05,
}


class MonitoringConfig(BaseModel):
    """Validated configuration for model performance, calibration, and output drift.

    Note:
        All thresholds and tolerances are heuristic defaults intended as starting
        points for tabular binary classification monitoring.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    min_labeled_samples: int = Field(
        default=30,
        ge=2,
        description="Minimum labeled observations required for performance and calibration.",
    )
    min_output_samples: int = Field(
        default=30,
        ge=2,
        description="Minimum valid model-output observations for prediction/confidence drift.",
    )
    high_confidence_threshold: float = Field(
        default=0.90,
        gt=0.0,
        le=1.0,
        description="Predicted-class confidence threshold for silent failure detection.",
    )
    low_confidence_threshold: float = Field(
        default=0.60,
        ge=0.0,
        lt=1.0,
        description="Predicted-class confidence threshold for low-confidence frequency tracking.",
    )
    calibration_bins: int = Field(
        default=10,
        ge=2,
        le=50,
        description="Number of equal-width probability bins in [0, 1] for calibration.",
    )
    max_failure_records: int = Field(
        default=25,
        ge=1,
        le=500,
        description="Maximum number of highest-confidence failure records to export.",
    )
    log_loss_eps: float = Field(
        default=1e-15,
        gt=0.0,
        le=1e-3,
        description="Probability clipping epsilon used in binary log loss.",
    )
    label_coverage_warning_diff: float = Field(
        default=15.0,
        ge=0.0,
        le=100.0,
        description="Percentage-point coverage gap triggering a comparability warning.",
    )
    min_label_coverage_pct_warning: float = Field(
        default=50.0,
        ge=0.0,
        le=100.0,
        description=(
            "Label coverage percentage below which representativeness warnings are emitted."
        ),
    )
    output_drift_alpha: float = Field(
        default=0.05,
        gt=0.0,
        lt=1.0,
        description="FDR significance level for model-output hypothesis tests.",
    )
    output_drift_bins: int = Field(
        default=10,
        ge=2,
        le=100,
        description="Reference-derived quantile bin count for probability and confidence drift.",
    )
    output_smoothing_epsilon: float = Field(
        default=1e-6,
        gt=0.0,
        lt=0.1,
        description="Smoothing constant for output-distribution PSI and JS distance.",
    )
    output_psi_moderate: float = Field(default=0.10, gt=0.0)
    output_psi_significant: float = Field(default=0.25, gt=0.0)
    output_js_moderate: float = Field(default=0.10, gt=0.0, le=1.0)
    output_js_significant: float = Field(default=0.20, gt=0.0, le=1.0)
    degradation_tolerances: dict[str, float] = Field(
        default_factory=lambda: dict(DEFAULT_DEGRADATION_TOLERANCES),
        description="Nonnegative metric-specific tolerances for degradation detection.",
    )

    @model_validator(mode="after")
    def _validate_monitoring_config(self) -> MonitoringConfig:
        if self.low_confidence_threshold >= self.high_confidence_threshold:
            raise ValueError(
                "`low_confidence_threshold` must be strictly less than `high_confidence_threshold`."
            )
        if self.output_psi_significant < self.output_psi_moderate:
            raise ValueError("`output_psi_significant` must be >= `output_psi_moderate`.")
        if self.output_js_significant < self.output_js_moderate:
            raise ValueError("`output_js_significant` must be >= `output_js_moderate`.")
        for metric_name, tol in self.degradation_tolerances.items():
            if not math.isfinite(tol) or tol < 0.0:
                raise ValueError(
                    f"Tolerance for '{metric_name}' must be finite and nonnegative, got {tol}."
                )
        return self

    def tolerance_for(self, metric_name: str) -> float:
        """Return configured degradation tolerance for ``metric_name``."""
        return self.degradation_tolerances.get(
            metric_name, DEFAULT_DEGRADATION_TOLERANCES.get(metric_name, 0.05)
        )


class MonitoringCapability(BaseModel):
    """Detected monitoring capabilities for reference and current datasets."""

    model_config = ConfigDict(extra="forbid")

    mode: MonitoringMode
    can_monitor_features: bool
    can_monitor_predictions: bool
    can_monitor_probabilities: bool
    can_monitor_confidence: bool
    reference_labeled: bool
    current_labeled: bool
    can_evaluate_reference_performance: bool
    can_evaluate_current_performance: bool
    can_compare_performance: bool
    notes: list[str] = Field(default_factory=list)


class OutputDistributionSummary(BaseModel):
    """Summary statistics for probability or predicted-class confidence."""

    model_config = ConfigDict(extra="forbid")

    count: int
    missing_count: int
    mean: float | None = None
    std: float | None = None
    min: float | None = None
    q10: float | None = None
    q25: float | None = None
    median: float | None = None
    q75: float | None = None
    q90: float | None = None
    max: float | None = None
    high_confidence_frequency: float | None = None
    low_confidence_frequency: float | None = None


class PredictionDriftResult(BaseModel):
    """Reference-vs-current drift summary for predicted binary class labels."""

    model_config = ConfigDict(extra="forbid")

    status: MetricStatus
    reference_count: int = 0
    current_count: int = 0
    reference_positive_rate: float | None = None
    current_positive_rate: float | None = None
    positive_rate_diff: float | None = None
    psi: float | None = None
    jensen_shannon_distance: float | None = None
    chi2_statistic: float | None = None
    raw_p_value: float | None = None
    adjusted_p_value: float | None = None
    drift_detected: bool = False
    warnings: list[str] = Field(default_factory=list)


class ContinuousOutputDriftResult(BaseModel):
    """Reference-vs-current drift summary for probability or confidence."""

    model_config = ConfigDict(extra="forbid")

    output_name: Literal["probability", "confidence"]
    status: MetricStatus
    reference_count: int = 0
    current_count: int = 0
    ks_statistic: float | None = None
    raw_p_value: float | None = None
    adjusted_p_value: float | None = None
    psi: float | None = None
    wasserstein_distance: float | None = None
    jensen_shannon_distance: float | None = None
    drift_detected: bool = False
    reference_summary: OutputDistributionSummary | None = None
    current_summary: OutputDistributionSummary | None = None
    warnings: list[str] = Field(default_factory=list)


class ConfusionMatrixResult(BaseModel):
    """Structured 2x2 binary confusion matrix with explicit label ordering."""

    model_config = ConfigDict(extra="forbid")

    labels: list[LabelValue]
    eligible_count: int
    tn: int
    fp: int
    fn: int
    tp: int
    raw_matrix: list[list[int]]
    normalized_matrix: list[list[float | None]]


class PerformanceMetricsResult(BaseModel):
    """Binary classification performance metrics for a single dataset."""

    model_config = ConfigDict(extra="forbid")

    status: MetricStatus
    total_count: int
    eligible_count: int
    label_coverage_pct: float
    accuracy: float | None = None
    balanced_accuracy: float | None = None
    precision: float | None = None
    recall: float | None = None
    specificity: float | None = None
    f1_score: float | None = None
    mcc: float | None = None
    roc_auc: float | None = None
    average_precision: float | None = None
    brier_score: float | None = None
    log_loss: float | None = None
    unavailable_reasons: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class CalibrationBin(BaseModel):
    """Single reliability-diagram bin for positive-class probability calibration."""

    model_config = ConfigDict(extra="forbid")

    bin_index: int
    lower_bound: float
    upper_bound: float
    count: int
    mean_predicted_probability: float | None = None
    observed_positive_frequency: float | None = None
    absolute_gap: float | None = None


class CalibrationResult(BaseModel):
    """Positive-class probability calibration summary and reliability bins."""

    model_config = ConfigDict(extra="forbid")

    status: MetricStatus
    eligible_count: int
    num_bins: int
    brier_score: float | None = None
    log_loss: float | None = None
    ece: float | None = None
    mce: float | None = None
    mean_predicted_probability: float | None = None
    observed_positive_frequency: float | None = None
    bins: list[CalibrationBin] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class FailureRecord(BaseModel):
    """Single confirmed high-confidence incorrect prediction record."""

    model_config = ConfigDict(extra="forbid")

    record_id: str | None = None
    row_index: int
    predicted_label: LabelValue
    actual_label: LabelValue
    probability: float
    confidence: float
    error_type: Literal["false_positive", "false_negative"]


class SilentFailureSummary(BaseModel):
    """Summary of confirmed high-confidence incorrect predictions."""

    model_config = ConfigDict(extra="forbid")

    status: MetricStatus
    confidence_threshold: float
    total_records: int
    labeled_eligible_records: int
    high_confidence_labeled_records: int
    high_confidence_incorrect_count: int
    overall_error_rate: float | None = None
    high_confidence_error_rate: float | None = None
    high_confidence_coverage: float | None = None
    silent_failure_rate: float | None = None
    false_positive_count: int = 0
    false_negative_count: int = 0
    top_failures: list[FailureRecord] = Field(default_factory=list)
    failure_records_truncated: bool = False
    omitted_failure_record_count: int = 0
    warnings: list[str] = Field(default_factory=list)


class MetricComparison(BaseModel):
    """Reference-vs-current comparison for a single performance or calibration metric."""

    model_config = ConfigDict(extra="forbid")

    metric_name: str
    reference_value: float | None = None
    current_value: float | None = None
    absolute_change: float | None = None
    relative_change: float | None = None
    expected_direction: Literal["higher_is_better", "lower_is_better"]
    degradation_status: DegradationStatus
    tolerance: float
    limitations: list[str] = Field(default_factory=list)


class PerformanceComparisonSummary(BaseModel):
    """Structured reference-vs-current performance and calibration comparisons."""

    model_config = ConfigDict(extra="forbid")

    status: MetricStatus
    reference_eligible_count: int
    current_eligible_count: int
    reference_coverage_pct: float
    current_coverage_pct: float
    comparability_warnings: list[str] = Field(default_factory=list)
    comparisons: list[MetricComparison] = Field(default_factory=list)


class ModelMonitoringReport(BaseModel):
    """Unified Day 3 model performance, calibration, output drift, and failure report."""

    model_config = ConfigDict(extra="forbid")

    validation_passed: bool
    blocking_errors: list[str] = Field(default_factory=list)
    quality_warnings: list[str] = Field(default_factory=list)
    capability: MonitoringCapability
    reference_label_coverage_pct: float | None = None
    current_label_coverage_pct: float | None = None

    prediction_drift: PredictionDriftResult | None = None
    probability_drift: ContinuousOutputDriftResult | None = None
    confidence_drift: ContinuousOutputDriftResult | None = None

    reference_performance: PerformanceMetricsResult | None = None
    current_performance: PerformanceMetricsResult | None = None
    reference_confusion_matrix: ConfusionMatrixResult | None = None
    current_confusion_matrix: ConfusionMatrixResult | None = None

    reference_calibration: CalibrationResult | None = None
    current_calibration: CalibrationResult | None = None

    reference_silent_failures: SilentFailureSummary | None = None
    current_silent_failures: SilentFailureSummary | None = None

    performance_comparison: PerformanceComparisonSummary | None = None
    metric_availability: dict[str, MetricStatus] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    config: MonitoringConfig

    def to_json_dict(self) -> dict[str, Any]:
        """Serialize report to strict JSON-compatible dict without NaN or Infinity."""
        payload = self.model_dump(mode="json")
        _assert_strict_json_numbers(payload)
        return payload


def _assert_strict_json_numbers(obj: Any, path: str = "root") -> None:
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError(f"Non-finite float encountered at {path}: {obj}")
    elif isinstance(obj, dict):
        for key, val in obj.items():
            _assert_strict_json_numbers(val, f"{path}.{key}")
    elif isinstance(obj, list):
        for idx, val in enumerate(obj):
            _assert_strict_json_numbers(val, f"{path}[{idx}]")
