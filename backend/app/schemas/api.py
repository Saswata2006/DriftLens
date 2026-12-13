"""Pydantic request and response schemas for the DriftLens REST API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.app.schemas.data_contract import DataContract


class HealthResponse(BaseModel):
    status: str
    service: str = "driftlens-api"


class ReadinessResponse(BaseModel):
    status: str
    database: str
    active_runs: int
    max_concurrent_runs: int


class ModelCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str | None = Field(default=None, min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=1024)
    task_type: str = Field(default="binary_classification", pattern="^binary_classification$")
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModelResponse(BaseModel):
    model_id: str
    name: str
    description: str | None
    task_type: str
    created_at: datetime
    metadata: dict[str, Any]


class ModelListResponse(BaseModel):
    items: list[ModelResponse]
    total: int
    limit: int
    offset: int


class ModelVersionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str | None = Field(default=None, min_length=1, max_length=64)
    version: str = Field(min_length=1, max_length=64)
    data_contract: DataContract
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModelVersionResponse(BaseModel):
    version_id: str
    model_id: str
    version: str
    data_contract: DataContract
    created_at: datetime
    metadata: dict[str, Any]


class ModelDetailResponse(ModelResponse):
    versions: list[ModelVersionResponse] = Field(default_factory=list)


class MonitoringRunSummaryResponse(BaseModel):
    run_id: str
    model_id: str
    version_id: str
    created_at: datetime
    execution_status: str
    overall_status: str
    reference_row_count: int
    current_row_count: int
    reference_fingerprint: str
    current_fingerprint: str
    schema_version: str
    duration_ms: float
    error_message: str | None = None


class MonitoringRunListResponse(BaseModel):
    items: list[MonitoringRunSummaryResponse]
    total: int
    limit: int
    offset: int


class MonitoringRunDetailResponse(MonitoringRunSummaryResponse):
    data_contract: dict[str, Any]
    configs: dict[str, Any]
    report: dict[str, Any]


class RunAlertsResponse(BaseModel):
    run_id: str
    total_alerts: int
    counts_by_severity: dict[str, int]
    slice_alerts_truncated: bool
    alerts: list[dict[str, Any]]


class RunSlicesResponse(BaseModel):
    run_id: str
    slice_analysis: dict[str, Any] | None


class DemoScenarioInfo(BaseModel):
    name: str
    description: str
    row_count: int
    is_synthetic: bool = True


class DemoScenariosResponse(BaseModel):
    scenarios: list[DemoScenarioInfo]


class DemoRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_name: str
    model_id: str | None = None
    version_id: str | None = None


class HistoryPoint(BaseModel):
    run_id: str
    model_id: str
    version_id: str
    version: str | None = None
    execution_timestamp: datetime
    execution_status: str
    overall_status: str
    reference_row_count: int
    current_row_count: int
    reference_fingerprint: str
    current_fingerprint: str
    evaluated_features: int | None = None
    drifted_features: int | None = None
    drift_share: float | None = None
    reference_label_coverage_pct: float | None = None
    current_label_coverage_pct: float | None = None
    accuracy: float | None = None
    f1_score: float | None = None
    roc_auc: float | None = None
    brier_score: float | None = None
    log_loss: float | None = None
    ece: float | None = None
    mce: float | None = None
    high_confidence_error_rate: float | None = None
    high_confidence_incorrect_count: int | None = None
    alert_info_count: int
    alert_warning_count: int
    alert_high_count: int
    alert_critical_count: int
    total_alerts: int


class ModelHistoryResponse(BaseModel):
    model_id: str
    version_id: str | None = None
    total: int
    limit: int
    offset: int
    comparability_warnings: list[str] = Field(default_factory=list)
    points: list[HistoryPoint] = Field(default_factory=list)
