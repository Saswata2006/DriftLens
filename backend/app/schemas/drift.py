"""Pydantic schemas for statistical drift configuration and reporting."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DriftStatus(StrEnum):
    """Feature-level and dataset-level drift classification."""

    STABLE = "stable"
    MODERATE_DRIFT = "moderate_drift"
    SIGNIFICANT_DRIFT = "significant_drift"
    INSUFFICIENT_DATA = "insufficient_data"
    UNAVAILABLE = "unavailable"


class DriftSeverity(StrEnum):
    """Normalized severity ranking for ordering features in reports."""

    NONE = "none"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    UNKNOWN = "unknown"


SEVERITY_RANK: dict[DriftSeverity, int] = {
    DriftSeverity.HIGH: 4,
    DriftSeverity.MODERATE: 3,
    DriftSeverity.LOW: 2,
    DriftSeverity.UNKNOWN: 1,
    DriftSeverity.NONE: 0,
}


class MissingValuePolicy(StrEnum):
    """Policy for handling missing values during drift metric computation."""

    EXCLUDE = "exclude"
    AS_CATEGORY = "as_category"


class FeatureDriftOverride(BaseModel):
    """Optional per-feature overrides for drift detection thresholds."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    alpha: float | None = Field(default=None, gt=0.0, lt=1.0)
    min_samples: int | None = Field(default=None, ge=2)
    num_bins: int | None = Field(default=None, ge=2, le=100)
    psi_moderate_threshold: float | None = Field(default=None, gt=0.0)
    psi_significant_threshold: float | None = Field(default=None, gt=0.0)
    ks_effect_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    js_moderate_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    js_significant_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    max_categorical_cardinality: int | None = Field(default=None, ge=2)

    @model_validator(mode="after")
    def _validate_override_pairs(self) -> FeatureDriftOverride:
        if (
            self.psi_moderate_threshold is not None
            and self.psi_significant_threshold is not None
            and self.psi_significant_threshold < self.psi_moderate_threshold
        ):
            raise ValueError("`psi_significant_threshold` must be >= `psi_moderate_threshold`.")
        if (
            self.js_moderate_threshold is not None
            and self.js_significant_threshold is not None
            and self.js_significant_threshold < self.js_moderate_threshold
        ):
            raise ValueError("`js_significant_threshold` must be >= `js_moderate_threshold`.")
        return self


class DriftConfig(BaseModel):
    """Validated configuration for statistical data drift detection.

    Default thresholds are sensible starting heuristics for tabular monitoring
    and are NOT universally optimal across all domains or sample sizes.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    alpha: float = Field(
        default=0.05,
        gt=0.0,
        lt=1.0,
        description="Target false discovery rate level for Benjamini-Hochberg correction.",
    )
    min_samples: int = Field(
        default=30,
        ge=2,
        description="Minimum valid observations required per dataset to evaluate a feature.",
    )
    num_bins: int = Field(
        default=10,
        ge=2,
        le=100,
        description="Target number of reference-derived quantile bins for numerical histograms.",
    )
    smoothing_epsilon: float = Field(
        default=1e-6,
        gt=0.0,
        lt=0.1,
        description="Additive probability smoothing constant for zero-proportion bins.",
    )
    psi_moderate_threshold: float = Field(
        default=0.1,
        gt=0.0,
        description="Heuristic PSI threshold for moderate distribution shift.",
    )
    psi_significant_threshold: float = Field(
        default=0.25,
        gt=0.0,
        description="Heuristic PSI threshold for significant distribution shift.",
    )
    ks_effect_threshold: float = Field(
        default=0.1,
        gt=0.0,
        le=1.0,
        description="Minimum KS statistic magnitude considered practically meaningful.",
    )
    js_moderate_threshold: float = Field(
        default=0.1,
        gt=0.0,
        le=1.0,
        description="Jensen-Shannon distance (base 2) threshold for moderate shift.",
    )
    js_significant_threshold: float = Field(
        default=0.2,
        gt=0.0,
        le=1.0,
        description="Jensen-Shannon distance (base 2) threshold for significant shift.",
    )
    max_categorical_cardinality: int = Field(
        default=50,
        ge=2,
        description="Maximum union category count supported for categorical drift evaluation.",
    )
    chi2_min_expected_freq: float = Field(
        default=5.0,
        gt=0.0,
        description="Minimum expected cell frequency threshold for chi-square validity.",
    )
    chi2_max_low_expected_pct: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        description=(
            "Maximum allowed fraction of cells with expected count < chi2_min_expected_freq."
        ),
    )
    dataset_drift_share_threshold: float = Field(
        default=0.3,
        gt=0.0,
        le=1.0,
        description="Share of evaluated features with drift required to flag dataset-level drift.",
    )
    missing_value_policy: MissingValuePolicy = Field(
        default=MissingValuePolicy.EXCLUDE,
        description="Policy for missing values ('exclude' or 'as_category' for categoricals).",
    )
    feature_overrides: dict[str, FeatureDriftOverride] = Field(
        default_factory=dict,
        description="Optional per-feature threshold overrides keyed by feature name.",
    )

    @model_validator(mode="after")
    def _validate_thresholds(self) -> DriftConfig:
        if self.psi_significant_threshold < self.psi_moderate_threshold:
            raise ValueError("`psi_significant_threshold` must be >= `psi_moderate_threshold`.")
        if self.js_significant_threshold < self.js_moderate_threshold:
            raise ValueError("`js_significant_threshold` must be >= `js_moderate_threshold`.")
        return self

    def resolve_for_feature(self, feature_name: str) -> DriftConfig:
        """Return an effective :class:`DriftConfig` with any feature override applied."""
        override = self.feature_overrides.get(feature_name)
        if override is None:
            return self
        updates = override.model_dump(exclude_none=True)
        if not updates:
            return self
        return DriftConfig.model_validate({**self.model_dump(), **updates})


class FeatureDriftResult(BaseModel):
    """Structured drift evaluation result for a single input feature."""

    model_config = ConfigDict(extra="forbid")

    feature_name: str
    feature_type: Literal["numerical", "categorical"]
    reference_count: int
    current_count: int
    reference_missing_count: int
    current_missing_count: int
    reference_excluded_count: int
    current_excluded_count: int

    metrics: dict[str, Any] = Field(default_factory=dict)

    primary_test_name: str | None = None
    raw_p_value: float | None = None
    adjusted_p_value: float | None = None
    raw_statistically_significant: bool | None = None
    is_statistically_significant: bool | None = None
    is_practically_significant: bool = False

    status: DriftStatus
    severity: DriftSeverity
    drift_detected: bool
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class DatasetDriftReport(BaseModel):
    """Dataset-level statistical drift report across all configured input features."""

    model_config = ConfigDict(extra="forbid")

    total_features: int
    evaluated_features: int
    drifted_features: int
    stable_features: int
    moderate_drift_count: int
    significant_drift_count: int
    insufficient_data_count: int
    unavailable_features: int
    drift_share: float
    evaluation_coverage: float
    dataset_status: DriftStatus

    reference_quality_valid: bool
    current_quality_valid: bool
    quality_blocking_errors: list[str] = Field(default_factory=list)
    quality_warnings: list[str] = Field(default_factory=list)
    feature_results: list[FeatureDriftResult] = Field(default_factory=list)
    config: DriftConfig

    def to_json_dict(self) -> dict[str, Any]:
        """Serialize to a strict JSON-compatible dict without NaN or Infinity."""
        payload = self.model_dump(mode="json")
        _assert_strict_json_numbers(payload)
        return payload


def _assert_strict_json_numbers(obj: Any, path: str = "root") -> None:
    """Recursively verify that no float in ``obj`` is NaN or Infinity."""
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError(f"Non-finite float encountered at {path}: {obj}")
    elif isinstance(obj, dict):
        for key, val in obj.items():
            _assert_strict_json_numbers(val, f"{path}.{key}")
    elif isinstance(obj, list):
        for idx, val in enumerate(obj):
            _assert_strict_json_numbers(val, f"{path}[{idx}]")
