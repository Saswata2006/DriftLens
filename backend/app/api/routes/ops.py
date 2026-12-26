"""Protected operational metrics and backup endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request

from backend.storage.backup import create_backup

router = APIRouter(prefix="/api/v1/ops", tags=["operations"])


@router.get("/metrics")
def metrics(request: Request) -> dict:
    return request.app.state.metrics.snapshot(
        active_runs=request.app.state.gate.active_runs,
        max_concurrent_runs=request.app.state.gate.max_concurrent_runs,
        database_ready=request.app.state.db.ping(),
    )


@router.post("/backups")
def backup(request: Request) -> dict:
    try:
        artifact = create_backup(
            request.app.state.db,
            request.app.state.settings.backup_dir,
            max_bytes=request.app.state.settings.max_backup_bytes,
        )
    except Exception:
        request.app.state.metrics.backup("failure")
        raise
    request.app.state.metrics.backup("success")
    return {"artifact": artifact.name}
