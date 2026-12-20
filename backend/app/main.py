"""FastAPI application factory for DriftLens."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.app.api.routes import demo, health, history, models, runs
from backend.app.core.config import AppSettings
from backend.app.core.errors import error_envelope, register_exception_handlers
from backend.app.services.history_service import HistoryService
from backend.app.services.model_service import ModelService
from backend.app.services.monitoring_service import MonitoringService, RunConcurrencyGate
from backend.storage.database import DatabaseManager
from backend.storage.migrations import apply_migrations
from backend.storage.repositories.models import ModelRepository
from backend.storage.repositories.runs import RunRepository


class _BodySizeExceededError(Exception):
    """Internal signal raised when streamed request body exceeds limit."""


class MaxRequestBodySizeMiddleware:
    """ASGI middleware enforcing an actual byte limit on incoming request bodies.

    Checks ``Content-Length`` when present and also counts streamed chunks so
    requests without ``Content-Length`` cannot bypass the limit.
    """

    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                if int(content_length.decode("ascii")) > self.max_body_bytes:
                    resp = JSONResponse(
                        status_code=413,
                        content=error_envelope(
                            "payload_too_large",
                            f"Request body exceeds limit ({self.max_body_bytes} bytes).",
                        ),
                    )
                    await resp(scope, receive, send)
                    return
            except ValueError:
                pass

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                received += len(body)
                if received > self.max_body_bytes:
                    raise _BodySizeExceededError()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodySizeExceededError:
            resp = JSONResponse(
                status_code=413,
                content=error_envelope(
                    "payload_too_large",
                    f"Request body exceeds limit ({self.max_body_bytes} bytes).",
                ),
            )
            await resp(scope, receive, send)


def create_app(settings: AppSettings | None = None) -> FastAPI:
    """Create and configure the DriftLens FastAPI application."""
    cfg = settings or AppSettings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = DatabaseManager(cfg.db_path)
        apply_migrations(db)
        model_repo = ModelRepository(db)
        run_repo = RunRepository(db)
        gate = RunConcurrencyGate(max_concurrent=cfg.max_concurrent_runs)

        app.state.settings = cfg
        app.state.db = db
        app.state.gate = gate
        app.state.model_repo = model_repo
        app.state.run_repo = run_repo
        app.state.model_service = ModelService(model_repo)
        app.state.monitoring_service = MonitoringService(
            model_repo=model_repo,
            run_repo=run_repo,
            settings=cfg,
            gate=gate,
        )
        app.state.history_service = HistoryService(db, model_repo)
        try:
            yield
        finally:
            db.close()

    app = FastAPI(
        title="DriftLens ML Observability API",
        version="0.1.0",
        description=(
            "Model-agnostic ML observability, statistical drift, calibration, "
            "and slice-based debugging API (single-process local deployment)."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(
        MaxRequestBodySizeMiddleware,
        max_body_bytes=cfg.max_request_body_bytes,
    )
    # Reject requests with an unexpected Host header. Without this, the API
    # accepts any Host, which is the precondition for a DNS-rebinding attack:
    # a malicious page can rebind its hostname to the loopback address and
    # reach this local API same-origin, bypassing CORS. Added last so it runs
    # outermost (Starlette applies middleware in reverse order of addition).
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=cfg.allowed_hosts,
    )

    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(models.router)
    app.include_router(runs.router)
    app.include_router(history.router)
    app.include_router(demo.router)

    return app


app = create_app()
