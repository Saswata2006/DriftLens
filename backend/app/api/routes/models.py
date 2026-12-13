"""Model registry endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Request

from backend.app.schemas.api import (
    ModelCreateRequest,
    ModelDetailResponse,
    ModelListResponse,
    ModelResponse,
    ModelVersionCreateRequest,
    ModelVersionResponse,
)

router = APIRouter(prefix="/api/v1/models", tags=["models"])


@router.post("", response_model=ModelResponse, status_code=201)
def register_model(payload: ModelCreateRequest, request: Request) -> ModelResponse:
    return request.app.state.model_service.register_model(payload)


@router.get("", response_model=ModelListResponse)
def list_models(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal["created_at", "name", "model_id"] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
) -> ModelListResponse:
    return request.app.state.model_service.list_models(
        limit=limit, offset=offset, sort_by=sort_by, sort_order=sort_order
    )


@router.get("/{model_id}", response_model=ModelDetailResponse)
def get_model(model_id: str, request: Request) -> ModelDetailResponse:
    return request.app.state.model_service.get_model_detail(model_id)


@router.post("/{model_id}/versions", response_model=ModelVersionResponse, status_code=201)
def register_model_version(
    model_id: str,
    payload: ModelVersionCreateRequest,
    request: Request,
) -> ModelVersionResponse:
    return request.app.state.model_service.register_version(model_id, payload)
