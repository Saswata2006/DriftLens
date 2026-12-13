"""Unified Day 4 monitoring report schema."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.app.schemas.alerts import (
    AlertConfig,
    AlertSummary,
    OverallMonitoringStatus,
    Recommendation,
)
from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.drift import DatasetDriftReport, DriftConfig
from backend.app.schemas.monitoring import ModelMonitoringReport, MonitoringConfig
from backend.app.schemas.quality import DataQualityReport
from backend.app.schemas.slices import SliceAnalysisReport, SliceConfig


class UnifiedMonitoringReport(BaseModel):
    """Top-level unified monitoring report combining Days 1–4 engines."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0.0"
    overall_status: OverallMonitoringStatus
    status_reasons: list[str] = Field(default_factory=list)
    analytical_availability: dict[str, str] = Field(default_factory=dict)

    data_contract: DataContract
    reference_quality: DataQualityReport
    current_quality: DataQualityReport
    input_drift: DatasetDriftReport | None = None
    model_monitoring: ModelMonitoringReport
    slice_analysis: SliceAnalysisReport | None = None

    alert_summary: AlertSummary
    recommendations: list[Recommendation] = Field(default_factory=list)

    drift_config: DriftConfig
    monitoring_config: MonitoringConfig
    slice_config: SliceConfig
    alert_config: AlertConfig

    limitations: list[str] = Field(default_factory=list)
    runtime_metadata: dict[str, Any] = Field(default_factory=dict)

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
