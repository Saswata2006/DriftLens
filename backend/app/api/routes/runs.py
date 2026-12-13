"""Monitoring run execution and inspection endpoints."""

from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import ValidationError

from backend.app.schemas.alerts import AlertConfig
from backend.app.schemas.api import (
    MonitoringRunDetailResponse,
    MonitoringRunListResponse,
    RunAlertsResponse,
    RunSlicesResponse,
)
from backend.app.schemas.drift import DriftConfig
from backend.app.schemas.monitoring import MonitoringConfig
from backend.app.schemas.slices import SliceConfig

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])


def _parse_optional_json_model[T](raw: str | None, model_cls: type[T], field_name: str) -> T | None:
    if raw is None or raw.strip() == "":
        return None
    try:
        parsed = json.loads(raw)
        return model_cls.model_validate(parsed)  # type: ignore[attr-defined, no-any-return]
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(
            status_code=422, detail=f"Invalid configuration in '{field_name}': {exc}"
        ) from exc


@router.post("", response_model=MonitoringRunDetailResponse, status_code=201)
async def create_monitoring_run(
    request: Request,
    version_id: Annotated[str, Form(...)],
    reference_file: Annotated[UploadFile, File(...)],
    current_file: Annotated[UploadFile, File(...)],
    drift_config_json: Annotated[str | None, Form()] = None,
    monitoring_config_json: Annotated[str | None, Form()] = None,
    slice_config_json: Annotated[str | None, Form()] = None,
    alert_config_json: Annotated[str | None, Form()] = None,
) -> MonitoringRunDetailResponse:
    d_cfg = _parse_optional_json_model(drift_config_json, DriftConfig, "drift_config_json")
    m_cfg = _parse_optional_json_model(
        monitoring_config_json, MonitoringConfig, "monitoring_config_json"
    )
    s_cfg = _parse_optional_json_model(slice_config_json, SliceConfig, "slice_config_json")
    a_cfg = _parse_optional_json_model(alert_config_json, AlertConfig, "alert_config_json")

    return await request.app.state.monitoring_service.execute_upload_run(
        version_id=version_id,
        reference_file=reference_file,
        current_file=current_file,
        drift_config=d_cfg,
        monitoring_config=m_cfg,
        slice_config=s_cfg,
        alert_config=a_cfg,
    )


@router.get("", response_model=MonitoringRunListResponse)
def list_runs(
    request: Request,
    model_id: str | None = Query(default=None),
    version_id: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal["created_at", "overall_status", "duration_ms", "run_id"] = Query(
        default="created_at"
    ),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
) -> MonitoringRunListResponse:
    return request.app.state.monitoring_service.list_runs(
        model_id=model_id,
        version_id=version_id,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get("/{run_id}", response_model=MonitoringRunDetailResponse)
def get_run(run_id: str, request: Request) -> MonitoringRunDetailResponse:
    return request.app.state.monitoring_service.get_run_detail(run_id)


@router.get("/{run_id}/alerts", response_model=RunAlertsResponse)
def get_run_alerts(run_id: str, request: Request) -> RunAlertsResponse:
    return request.app.state.monitoring_service.get_run_alerts(run_id)


@router.get("/{run_id}/slices", response_model=RunSlicesResponse)
def get_run_slices(run_id: str, request: Request) -> RunSlicesResponse:
    return request.app.state.monitoring_service.get_run_slices(run_id)
