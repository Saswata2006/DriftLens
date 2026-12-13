"""Allowlisted synthetic demo scenario endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request

from backend.app.schemas.api import (
    DemoRunRequest,
    DemoScenariosResponse,
    MonitoringRunDetailResponse,
)

router = APIRouter(prefix="/api/v1/demo", tags=["demo"])


@router.get("/scenarios", response_model=DemoScenariosResponse)
def list_demo_scenarios(request: Request) -> DemoScenariosResponse:
    return DemoScenariosResponse(
        scenarios=request.app.state.monitoring_service.list_demo_scenarios()
    )


@router.post("/runs", response_model=MonitoringRunDetailResponse, status_code=201)
async def run_demo_scenario(
    payload: DemoRunRequest, request: Request
) -> MonitoringRunDetailResponse:
    return await request.app.state.monitoring_service.execute_demo_run(
        scenario_name=payload.scenario_name,
        model_id=payload.model_id,
        version_id=payload.version_id,
    )
