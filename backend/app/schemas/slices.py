"""Pydantic schemas for Day 4 slice-based model debugging."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.schemas.monitoring import (
    CalibrationResult,
    ConfusionMatrixResult,
    PerformanceComparisonSummary,
    PerformanceMetricsResult,
    SilentFailureSummary,
)


class SliceOrigin(StrEnum):
    """Origin of a slice definition."""

    AUTOMATIC = "automatic"
    USER_DEFINED = "user_defined"


class SliceOperator(StrEnum):
    """Supported validated slice filter operators (no arbitrary expressions)."""

    EQ = "eq"
    INTERVAL = "interval"
    IS_MISSING = "is_missing"


class SliceSupportStatus(StrEnum):
    """Statistical reliability and support status for a slice evaluation."""

    SUPPORTED = "supported"
    INSUFFICIENT_REFERENCE_SUPPORT = "insufficient_reference_support"
    INSUFFICIENT_CURRENT_SUPPORT = "insufficient_current_support"
    INSUFFICIENT_GROUND_TRUTH = "insufficient_ground_truth"
    INSUFFICIENT_CLASS_SUPPORT = "insufficient_class_support"
    INVALID_INPUT = "invalid_input"


class SliceRankingCriterion(StrEnum):
    """Supported deterministic criteria for ranking worst-performing slices."""

    LOWEST_ACCURACY = "lowest_accuracy"
    LOWEST_F1 = "lowest_f1"
    LARGEST_ACCURACY_DROP = "largest_accuracy_drop"
    LARGEST_F1_DROP = "largest_f1_drop"
    LARGEST_OVERALL_ACCURACY_GAP = "largest_overall_accuracy_gap"
    LARGEST_COMPLEMENT_ACCURACY_GAP = "largest_complement_accuracy_gap"
    HIGHEST_HC_ERROR_RATE = "highest_hc_error_rate"
    HIGHEST_ERROR_CONTRIBUTION = "highest_error_contribution"


class SliceCondition(BaseModel):
    """Explicit, validated single-feature filter condition."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    feature_name: str
    operator: SliceOperator
    value: str | int | float | bool | None = None
    lower_bound: float | None = None
    upper_bound: float | None = None
    include_lower: bool = True
    include_upper: bool = False
    lower_open: bool = False
    upper_open: bool = False

    @model_validator(mode="after")
    def _validate_condition(self) -> SliceCondition:
        if self.operator == SliceOperator.EQ and self.value is None:
            raise ValueError("`eq` slice condition requires a non-None `value`.")
        if self.operator == SliceOperator.INTERVAL:
            if self.lower_bound is None and not self.lower_open:
                raise ValueError("`interval` requires `lower_bound` unless `lower_open=True`.")
            if self.upper_bound is None and not self.upper_open:
                raise ValueError("`interval` requires `upper_bound` unless `upper_open=True`.")
            if (
                self.lower_bound is not None
                and self.upper_bound is not None
                and self.lower_bound > self.upper_bound
            ):
                raise ValueError("`lower_bound` must be <= `upper_bound`.")
        return self


class SliceDefinition(BaseModel):
    """Validated definition of a 1D or 2D population slice."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    slice_id: str
    name: str
    feature_names: list[str]
    conditions: list[SliceCondition] = Field(min_length=1, max_length=2)
    origin: SliceOrigin = SliceOrigin.AUTOMATIC
    boundary_semantics: str = ""
    description: str | None = None

    @model_validator(mode="after")
    def _validate_slice_definition(self) -> SliceDefinition:
        cond_features = [c.feature_name for c in self.conditions]
        if len(set(cond_features)) != len(cond_features):
            raise ValueError("Conjunction conditions must reference distinct features.")
        if set(self.feature_names) != set(cond_features):
            raise ValueError("`feature_names` must match the features in `conditions`.")
        return self


class SliceConfig(BaseModel):
    """Validated configuration for slice discovery, evaluation, and ranking."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    min_slice_records: int = Field(default=50, ge=5)
    min_labeled_slice_records: int = Field(default=50, ge=5)
    min_class_observations: int = Field(default=10, ge=1)
    max_features_considered: int = Field(default=20, ge=1, le=200)
    max_slices_per_feature: int = Field(default=10, ge=1, le=50)
    max_total_evaluated_slices: int = Field(default=100, ge=1, le=500)
    max_ranked_slices: int = Field(default=20, ge=1, le=100)
    numerical_quantile_bins: int = Field(default=4, ge=2, le=20)
    max_categorical_cardinality: int = Field(default=20, ge=2, le=100)
    accuracy_degradation_threshold: float = Field(default=0.10, ge=0.0, le=1.0)
    f1_degradation_threshold: float = Field(
        default=0.10,
        ge=0.0,
        le=1.0,
        deprecated=True,
        description=(
            "Deprecated compatibility field; accepted in old reports but does not trigger "
            "slice alerts. Exploratory F1 changes need class-aware uncertainty evidence."
        ),
    )
    overall_gap_threshold: float = Field(default=0.05, ge=0.0, le=1.0)
    complement_gap_threshold: float = Field(default=0.05, ge=0.0, le=1.0)
    wilson_confidence_level: float = Field(default=0.95, gt=0.5, lt=1.0)
    enable_within_slice_drift: bool = True
    max_within_slice_drift_analyses: int = Field(default=10, ge=0, le=50)
    ranking_criterion: SliceRankingCriterion = SliceRankingCriterion.LARGEST_OVERALL_ACCURACY_GAP


class WilsonInterval(BaseModel):
    """Wilson score confidence interval for a binomial proportion."""

    model_config = ConfigDict(extra="forbid")

    estimate: float
    lower: float
    upper: float
    n: int
    confidence_level: float


class SlicePopulationShift(BaseModel):
    """Population share comparison for a slice between reference and current."""

    model_config = ConfigDict(extra="forbid")

    reference_share: float
    current_share: float
    share_diff_pp: float
    relative_change: float | None = None
    is_new_segment: bool = False
    is_disappeared_segment: bool = False


class SliceEvaluationResult(BaseModel):
    """Detailed evaluation of a single slice across reference and current datasets."""

    model_config = ConfigDict(extra="forbid")

    slice_def: SliceDefinition
    support_status: SliceSupportStatus

    reference_total_records: int
    current_total_records: int
    reference_labeled_records: int
    current_labeled_records: int
    current_labeled_population_share: float | None = None
    reference_label_coverage_pct: float
    current_label_coverage_pct: float
    population_shift: SlicePopulationShift

    reference_actual_positive_rate: float | None = None
    current_actual_positive_rate: float | None = None
    reference_predicted_positive_rate: float | None = None
    current_predicted_positive_rate: float | None = None

    reference_performance: PerformanceMetricsResult | None = None
    current_performance: PerformanceMetricsResult | None = None
    reference_confusion_matrix: ConfusionMatrixResult | None = None
    current_confusion_matrix: ConfusionMatrixResult | None = None
    reference_calibration: CalibrationResult | None = None
    current_calibration: CalibrationResult | None = None
    current_silent_failures: SilentFailureSummary | None = None
    performance_comparison: PerformanceComparisonSummary | None = None

    overall_accuracy_gap: float | None = None
    reference_overall_accuracy_gap: float | None = None
    complement_accuracy_gap: float | None = None
    overall_f1_gap: float | None = None
    complement_f1_gap: float | None = None

    wilson_accuracy: WilsonInterval | None = None
    wilson_error_rate: WilsonInterval | None = None
    error_contribution_share: float | None = None

    within_slice_drift_summary: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class RankedSlice(BaseModel):
    """Single slice entry in a deterministic worst-performing slice ranking."""

    model_config = ConfigDict(extra="forbid")

    rank: int
    slice_id: str
    slice_name: str
    criterion: SliceRankingCriterion
    score: float
    reason: str
    evaluation: SliceEvaluationResult


class SkippedSliceInfo(BaseModel):
    """Record of a slice skipped or truncated during discovery."""

    model_config = ConfigDict(extra="forbid")

    feature_name: str
    reason: str


class SliceAnalysisReport(BaseModel):
    """Aggregate slice-based model debugging report."""

    model_config = ConfigDict(extra="forbid")

    validation_passed: bool
    total_discovered_slices: int
    evaluated_slices_count: int
    supported_slices_count: int
    insufficient_support_count: int
    ranking_criterion: SliceRankingCriterion
    ranked_slices: list[RankedSlice] = Field(default_factory=list)
    all_evaluations: list[SliceEvaluationResult] = Field(default_factory=list)
    skipped_slices: list[SkippedSliceInfo] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    config: SliceConfig

    def to_json_dict(self) -> dict[str, Any]:
        """Serialize to strict JSON-compatible dict without NaN or Infinity."""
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
