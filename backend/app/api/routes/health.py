"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from backend.app.core.errors import error_envelope
from backend.app.schemas.api import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Liveness check."""
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadinessResponse)
def readiness_check(request: Request) -> ReadinessResponse | JSONResponse:
    """Readiness check verifying DuckDB connectivity and run concurrency gate."""
    db = request.app.state.db
    gate = request.app.state.gate
    try:
        ok = db.ping()
    except Exception:
        ok = False

    if not ok:
        return JSONResponse(
            status_code=503,
            content=error_envelope("not_ready", "Database is not ready."),
        )

    return ReadinessResponse(
        status="ready",
        database="ok",
        active_runs=gate.active_runs,
        max_concurrent_runs=gate.max_concurrent_runs,
    )
