"""Pydantic schemas for evidence-based alerts, status precedence, and recommendations."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AlertSeverity(StrEnum):
    """Alert severity levels ordered from informational to critical."""

    INFO = "info"
    WARNING = "warning"
    HIGH = "high"
    CRITICAL = "critical"


ALERT_SEVERITY_RANK: dict[AlertSeverity, int] = {
    AlertSeverity.CRITICAL: 4,
    AlertSeverity.HIGH: 3,
    AlertSeverity.WARNING: 2,
    AlertSeverity.INFO: 1,
}


class AlertType(StrEnum):
    """Alert domain categories."""

    DATA_QUALITY = "data_quality"
    INPUT_DRIFT = "input_drift"
    MODEL_OUTPUT_DRIFT = "model_output_drift"
    MODEL_PERFORMANCE = "model_performance"
    CALIBRATION = "calibration"
    SLICE_PERFORMANCE = "slice_performance"
    MONITORING_AVAILABILITY = "monitoring_availability"


class OverallMonitoringStatus(StrEnum):
    """Overall monitoring health status with explicit precedence rules."""

    INVALID_INPUT = "invalid_input"
    CRITICAL = "critical"
    ACTION_REQUIRED = "action_required"
    WARNING = "warning"
    LIMITED_VISIBILITY = "limited_visibility"
    INSUFFICIENT_DATA = "insufficient_data"
    HEALTHY = "healthy"


class AlertConfig(BaseModel):
    """Validated configuration for Day 4 alert generation rules."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_slice_alerts: int = Field(default=10, ge=1, le=100)
    hc_error_rate_warning: float = Field(default=0.15, ge=0.0, le=1.0)
    hc_error_rate_high: float = Field(default=0.30, ge=0.0, le=1.0)
    min_hc_support_for_alert: int = Field(default=20, ge=1)
    sparse_bin_min_count: int = Field(default=30, ge=1)
    min_input_drift_coverage: float = Field(default=0.5, ge=0.0, le=1.0)
    slice_min_error_contribution_alert: float = Field(default=0.25, ge=0.0, le=1.0)
    slice_min_excess_error_contribution: float = Field(default=0.10, ge=0.0, le=1.0)


class Alert(BaseModel):
    """Structured, evidence-traceable monitoring alert."""

    model_config = ConfigDict(extra="forbid")

    alert_id: str
    alert_type: AlertType
    severity: AlertSeverity
    affected_entity: str
    metric_name: str
    observed_value: float | str | None = None
    reference_value: float | str | None = None
    threshold: float | str | None = None
    evidence_summary: str
    sample_support: int | None = None
    warnings: list[str] = Field(default_factory=list)
    recommended_action: str


class AlertSummary(BaseModel):
    """Aggregated, deduplicated, and bounded alert collection."""

    model_config = ConfigDict(extra="forbid")

    policy_version: str = "legacy_v1"
    total_alerts: int
    counts_by_severity: dict[str, int]
    slice_alerts_truncated: bool = False
    total_slice_alerts_before_cap: int = 0
    alerts: list[Alert] = Field(default_factory=list)


class Recommendation(BaseModel):
    """Deterministic, evidence-based diagnostic recommendation."""

    model_config = ConfigDict(extra="forbid")

    recommendation_id: str
    category: str
    priority: AlertSeverity
    title: str
    rationale: str
    supporting_evidence: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
