"""Application service for monitoring model and version registration."""

from __future__ import annotations

from backend.app.schemas.api import (
    ModelCreateRequest,
    ModelDetailResponse,
    ModelListResponse,
    ModelResponse,
    ModelVersionCreateRequest,
    ModelVersionResponse,
)
from backend.storage.repositories.models import ModelRecord, ModelRepository, ModelVersionRecord


def _to_model_resp(rec: ModelRecord) -> ModelResponse:
    return ModelResponse(
        model_id=rec.model_id,
        name=rec.name,
        description=rec.description,
        task_type=rec.task_type,
        created_at=rec.created_at,
        metadata=rec.metadata,
    )


def _to_version_resp(rec: ModelVersionRecord) -> ModelVersionResponse:
    return ModelVersionResponse(
        version_id=rec.version_id,
        model_id=rec.model_id,
        version=rec.version,
        data_contract=rec.data_contract,
        created_at=rec.created_at,
        metadata=rec.metadata,
    )


class ModelService:
    """Business logic for model registry operations."""

    def __init__(self, repo: ModelRepository) -> None:
        self._repo = repo

    def register_model(self, req: ModelCreateRequest) -> ModelResponse:
        rec = self._repo.create_model(
            model_id=req.model_id,
            name=req.name,
            description=req.description,
            task_type=req.task_type,
            metadata=req.metadata,
        )
        return _to_model_resp(rec)

    def list_models(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> ModelListResponse:
        items, total = self._repo.list_models(
            limit=limit, offset=offset, sort_by=sort_by, sort_order=sort_order
        )
        return ModelListResponse(
            items=[_to_model_resp(r) for r in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_model_detail(self, model_id: str) -> ModelDetailResponse:
        rec = self._repo.get_model(model_id)
        versions = self._repo.list_versions(model_id)
        return ModelDetailResponse(
            **_to_model_resp(rec).model_dump(),
            versions=[_to_version_resp(v) for v in versions],
        )

    def register_version(
        self, model_id: str, req: ModelVersionCreateRequest
    ) -> ModelVersionResponse:
        rec = self._repo.create_version(
            model_id=model_id,
            version=req.version,
            data_contract=req.data_contract,
            version_id=req.version_id,
            metadata=req.metadata,
        )
        return _to_version_resp(rec)
