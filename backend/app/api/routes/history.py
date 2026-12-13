"""Historical monitoring trend endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Request

from backend.app.schemas.api import ModelHistoryResponse

router = APIRouter(prefix="/api/v1/models", tags=["history"])


@router.get("/{model_id}/history", response_model=ModelHistoryResponse)
def get_model_history(
    model_id: str,
    request: Request,
    version_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
) -> ModelHistoryResponse:
    return request.app.state.history_service.get_model_history(
        model_id,
        version_id=version_id,
        limit=limit,
        offset=offset,
        sort_order=sort_order,
    )
