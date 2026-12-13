"""Model and model-version registry repository backed by DuckDB."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from backend.app.core.exceptions import ConflictError, ResourceNotFoundError
from backend.app.schemas.data_contract import DataContract
from backend.storage.database import DatabaseManager

ALLOWED_MODEL_SORT_FIELDS: dict[str, str] = {
    "created_at": "created_at",
    "name": "name",
    "model_id": "model_id",
}


@dataclass(frozen=True)
class ModelRecord:
    model_id: str
    name: str
    description: str | None
    task_type: str
    created_at: datetime
    metadata: dict[str, Any]


@dataclass(frozen=True)
class ModelVersionRecord:
    version_id: str
    model_id: str
    version: str
    data_contract: DataContract
    created_at: datetime
    metadata: dict[str, Any]


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class ModelRepository:
    """Parameterized CRUD repository for monitoring models and versions."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def create_model(
        self,
        *,
        name: str,
        description: str | None = None,
        task_type: str = "binary_classification",
        model_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ModelRecord:
        resolved_id = model_id or f"mdl_{uuid.uuid4().hex[:12]}"
        now = datetime.now(tz=UTC)
        meta = metadata or {}

        with self._db.transaction() as conn:
            dup = conn.execute("SELECT 1 FROM models WHERE model_id = ?", [resolved_id]).fetchone()
            if dup is not None:
                raise ConflictError(f"Model with model_id '{resolved_id}' already exists.")

            conn.execute(
                """
                INSERT INTO models (
                    model_id, name, description, task_type, created_at, metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [resolved_id, name, description, task_type, now, json.dumps(meta)],
            )

        return ModelRecord(
            model_id=resolved_id,
            name=name,
            description=description,
            task_type=task_type,
            created_at=now,
            metadata=meta,
        )

    def get_model(self, model_id: str) -> ModelRecord:
        with self._db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT model_id, name, description, task_type, created_at, metadata_json
                FROM models WHERE model_id = ?
                """,
                [model_id],
            ).fetchone()
        if row is None:
            raise ResourceNotFoundError(f"Model '{model_id}' not found.")
        return ModelRecord(
            model_id=row[0],
            name=row[1],
            description=row[2],
            task_type=row[3],
            created_at=_to_utc(row[4]),
            metadata=json.loads(row[5]),
        )

    def list_models(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[ModelRecord], int]:
        col = ALLOWED_MODEL_SORT_FIELDS.get(sort_by)
        if col is None:
            raise ValueError(f"Unsupported sort field: '{sort_by}'")
        direction = "DESC" if sort_order.lower() == "desc" else "ASC"

        with self._db.read_connection() as conn:
            total_row = conn.execute("SELECT COUNT(*) FROM models").fetchone()
            total = int(total_row[0]) if total_row else 0
            rows = conn.execute(
                f"""
                SELECT model_id, name, description, task_type, created_at, metadata_json
                FROM models
                ORDER BY {col} {direction}, model_id ASC
                LIMIT ? OFFSET ?
                """,
                [limit, offset],
            ).fetchall()

        items = [
            ModelRecord(
                model_id=r[0],
                name=r[1],
                description=r[2],
                task_type=r[3],
                created_at=_to_utc(r[4]),
                metadata=json.loads(r[5]),
            )
            for r in rows
        ]
        return items, total

    def create_version(
        self,
        *,
        model_id: str,
        version: str,
        data_contract: DataContract,
        version_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ModelVersionRecord:
        resolved_vid = version_id or f"ver_{uuid.uuid4().hex[:12]}"
        now = datetime.now(tz=UTC)
        meta = metadata or {}

        with self._db.transaction() as conn:
            model_exists = conn.execute(
                "SELECT 1 FROM models WHERE model_id = ?", [model_id]
            ).fetchone()
            if model_exists is None:
                raise ResourceNotFoundError(f"Model '{model_id}' not found.")

            dup = conn.execute(
                """
                SELECT 1 FROM model_versions
                WHERE version_id = ? OR (model_id = ? AND version = ?)
                """,
                [resolved_vid, model_id, version],
            ).fetchone()
            if dup is not None:
                raise ConflictError(
                    f"Version '{version}' (or id '{resolved_vid}') already exists "
                    f"for model '{model_id}'."
                )

            conn.execute(
                """
                INSERT INTO model_versions
                (version_id, model_id, version, data_contract_json, created_at, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    resolved_vid,
                    model_id,
                    version,
                    data_contract.model_dump_json(),
                    now,
                    json.dumps(meta),
                ],
            )

        return ModelVersionRecord(
            version_id=resolved_vid,
            model_id=model_id,
            version=version,
            data_contract=data_contract,
            created_at=now,
            metadata=meta,
        )

    def get_version_by_id(self, version_id: str) -> ModelVersionRecord:
        with self._db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT version_id, model_id, version, data_contract_json, created_at, metadata_json
                FROM model_versions WHERE version_id = ?
                """,
                [version_id],
            ).fetchone()
        if row is None:
            raise ResourceNotFoundError(f"Model version '{version_id}' not found.")
        return ModelVersionRecord(
            version_id=row[0],
            model_id=row[1],
            version=row[2],
            data_contract=DataContract.model_validate_json(row[3]),
            created_at=_to_utc(row[4]),
            metadata=json.loads(row[5]),
        )

    def list_versions(self, model_id: str) -> list[ModelVersionRecord]:
        self.get_model(model_id)
        with self._db.read_connection() as conn:
            rows = conn.execute(
                """
                SELECT version_id, model_id, version, data_contract_json, created_at, metadata_json
                FROM model_versions
                WHERE model_id = ?
                ORDER BY created_at DESC, version_id ASC
                """,
                [model_id],
            ).fetchall()
        return [
            ModelVersionRecord(
                version_id=r[0],
                model_id=r[1],
                version=r[2],
                data_contract=DataContract.model_validate_json(r[3]),
                created_at=_to_utc(r[4]),
                metadata=json.loads(r[5]),
            )
            for r in rows
        ]
