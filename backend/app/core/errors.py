"""Machine-readable API error envelope and exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.app.core.exceptions import (
    CapacityExceededError,
    ConflictError,
    DataIngestionError,
    FileSizeLimitError,
    ResourceLimitError,
    ResourceNotFoundError,
    StorageError,
)
from backend.app.core.logging import get_logger

logger = get_logger(__name__)


def error_envelope(
    code: str,
    message: str,
    details: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    """Build a consistent, safe JSON error envelope."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details if details is not None else {},
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers that never leak tracebacks or server paths."""

    @app.exception_handler(ResourceNotFoundError)
    async def _not_found(_: Request, exc: ResourceNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content=error_envelope("not_found", str(exc)),
        )

    @app.exception_handler(ConflictError)
    async def _conflict(_: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content=error_envelope("conflict", str(exc)),
        )

    @app.exception_handler(CapacityExceededError)
    async def _capacity(_: Request, exc: CapacityExceededError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content=error_envelope("capacity_exceeded", str(exc)),
        )

    @app.exception_handler(StorageError)
    async def _storage(_: Request, exc: StorageError) -> JSONResponse:
        logger.error("Storage failure", extra={"context": {"error_type": type(exc).__name__}})
        return JSONResponse(
            status_code=503,
            content=error_envelope("storage_unavailable", "Database operation failed."),
        )

    @app.exception_handler(FileSizeLimitError)
    async def _file_too_large(_: Request, __: FileSizeLimitError) -> JSONResponse:
        return JSONResponse(
            status_code=413,
            content=error_envelope("payload_too_large", "Uploaded file exceeds size limit."),
        )

    @app.exception_handler(ResourceLimitError)
    async def _resource_limit(_: Request, __: ResourceLimitError) -> JSONResponse:
        return JSONResponse(
            status_code=413,
            content=error_envelope("resource_limit_exceeded", "Dataset exceeds resource limits."),
        )

    @app.exception_handler(DataIngestionError)
    async def _ingestion(_: Request, exc: DataIngestionError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=error_envelope("invalid_dataset", type(exc).__name__),
        )

    @app.exception_handler(RequestValidationError)
    async def _req_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=error_envelope(
                "validation_error",
                "Request validation failed.",
                details=exc.errors(),
            ),
        )

    @app.exception_handler(HTTPException)
    async def _http_exc(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_envelope("http_error", str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "Unhandled internal error",
            extra={"context": {"error_type": type(exc).__name__}},
        )
        return JSONResponse(
            status_code=500,
            content=error_envelope("internal_error", "An unexpected internal error occurred."),
        )
