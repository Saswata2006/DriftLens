"""FastAPI application factory for DriftLens."""

from __future__ import annotations

import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.app.api.routes import auth, demo, health, history, models, ops, runs
from backend.app.core.auth import COOKIE_NAME, AuthManager
from backend.app.core.config import AppSettings, validate_cors_origins
from backend.app.core.errors import error_envelope, register_exception_handlers
from backend.app.core.logging import get_logger
from backend.app.core.metrics import OperationalMetrics
from backend.app.core.trusted_host import StrictTrustedHostMiddleware, validate_allowed_hosts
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
    allowed_hosts = validate_allowed_hosts(cfg.allowed_hosts)
    cors_origins = validate_cors_origins(cfg.cors_origins)
    logger = get_logger("driftlens.http")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.auth = AuthManager(cfg)
        app.state.metrics = OperationalMetrics()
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
            metrics=app.state.metrics,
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
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )
    app.add_middleware(
        MaxRequestBodySizeMiddleware,
        max_body_bytes=cfg.max_request_body_bytes,
    )

    register_exception_handlers(app)

    @app.middleware("http")
    async def owner_access(request: Request, call_next):
        started = time.perf_counter()
        request_id = secrets.token_hex(12)
        path = request.url.path
        public = request.method == "OPTIONS" or path in {"/health", "/ready", "/auth/login"}
        status = 500
        try:
            origin = request.headers.get("origin")
            if origin and origin not in cors_origins:
                response = JSONResponse(
                    status_code=403, content=error_envelope("forbidden", "Forbidden")
                )
            elif public:
                response = await call_next(request)
            else:
                session = request.app.state.auth.session(request.cookies.get(COOKIE_NAME))
                if session is None:
                    response = JSONResponse(
                        status_code=401,
                        content=error_envelope("unauthorized", "Authentication required"),
                    )
                elif request.method not in {
                    "GET",
                    "HEAD",
                    "OPTIONS",
                } and not secrets.compare_digest(
                    request.headers.get("x-csrf-token", ""), session.csrf_token
                ):
                    response = JSONResponse(
                        status_code=403,
                        content=error_envelope("csrf_failed", "CSRF token required"),
                    )
                else:
                    request.state.owner_session = session
                    if (
                        request.method == "POST"
                        and path in {"/api/v1/runs", "/api/v1/demo/runs"}
                        and not request.app.state.auth.allow_expensive(
                            request.client.host if request.client else "unknown"
                        )
                    ):
                        response = JSONResponse(
                            status_code=429,
                            content=error_envelope("rate_limited", "Request limit exceeded"),
                        )
                    else:
                        response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            route = request.scope.get("route")
            endpoint = getattr(route, "path", "blocked")
            if hasattr(request.app.state, "metrics"):
                request.app.state.metrics.request(endpoint, request.method, status)
            logger.info(
                "HTTP request",
                extra={
                    "context": {
                        "request_id": request_id,
                        "endpoint": endpoint,
                        "method": request.method,
                        "status": status,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    }
                },
            )

    app.add_middleware(
        StrictTrustedHostMiddleware,
        allowed_hosts=allowed_hosts,
        www_redirect=False,
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(ops.router)
    app.include_router(models.router)
    app.include_router(runs.router)
    app.include_router(history.router)
    app.include_router(demo.router)

    return app


app = create_app()
