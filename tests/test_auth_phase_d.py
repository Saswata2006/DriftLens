"""Single-owner authentication, session, CSRF, and rate-limit contracts."""

from __future__ import annotations

import os
import time
from dataclasses import replace
from pathlib import Path

import pytest
from backend.app.core.auth import COOKIE_NAME
from backend.app.core.config import AppSettings
from backend.app.main import create_app
from fastapi.testclient import TestClient


def _settings(tmp_path: Path) -> AppSettings:
    return AppSettings(db_path=tmp_path / "auth.duckdb", data_dir=tmp_path / "data")


def _login(client: TestClient, password: str | None = None):
    return client.post(
        "/auth/login",
        json={
            "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
            "password": password or os.environ["_DRIFTLENS_TEST_PASSWORD"],
        },
    )


def test_authentication_session_csrf_and_logout(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/v1/models").status_code == 401
        assert client.get("/auth/session").status_code == 401
        assert _login(client, "incorrect").status_code == 401
        login = _login(client)
        assert login.status_code == 200
        assert "httponly" in login.headers["set-cookie"].lower()
        assert "samesite=lax" in login.headers["set-cookie"].lower()
        assert client.get("/api/v1/models").status_code == 200
        assert client.post("/api/v1/models", json={"name": "blocked"}).status_code == 403
        csrf = client.get("/auth/session").json()["csrf_token"]
        assert (
            client.post(
                "/api/v1/models", json={"name": "allowed"}, headers={"X-CSRF-Token": csrf}
            ).status_code
            == 201
        )
        assert client.post("/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
        assert client.get("/api/v1/models").status_code == 401


def test_expiration_rate_limit_and_origin(tmp_path: Path) -> None:
    settings = replace(_settings(tmp_path), login_attempts_per_minute=2)
    app = create_app(settings)
    with TestClient(app, base_url="http://localhost") as client:
        assert _login(client, "wrong").status_code == 401
        assert _login(client, "wrong").status_code == 401
        assert _login(client).status_code == 429
        assert (
            client.get("/api/v1/models", headers={"Origin": "https://evil.example"}).status_code
            == 403
        )
    app = create_app(_settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        assert _login(client).status_code == 200
        token = client.cookies.get(COOKIE_NAME)
        assert token
        app.state.auth._sessions[token].expires_at = time.monotonic() - 1
        assert client.get("/api/v1/models").status_code == 401


def test_missing_owner_configuration_fails_closed(tmp_path: Path) -> None:
    settings = replace(_settings(tmp_path), owner_username="", owner_password_hash="")
    with (
        pytest.raises(RuntimeError, match="Owner authentication configuration is required"),
        TestClient(create_app(settings), base_url="http://localhost"),
    ):
        pass


def test_protected_metrics_backup_and_expensive_request_limit(tmp_path: Path) -> None:
    settings = replace(
        _settings(tmp_path),
        backup_dir=tmp_path / "backups",
        expensive_requests_per_minute=1,
        max_concurrent_runs=3,
    )
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        assert client.get("/ready").json() == {"status": "ready"}
        assert client.get("/api/v1/ops/metrics").status_code == 401
        assert _login(client).status_code == 200
        csrf = client.get("/auth/session").json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}
        assert client.post("/api/v1/demo/runs", json={}, headers=headers).status_code == 422
        assert client.post("/api/v1/demo/runs", json={}, headers=headers).status_code == 429
        metrics = client.get("/api/v1/ops/metrics")
        assert metrics.status_code == 200
        assert metrics.json()["database_ready"] is True
        assert metrics.json()["active_monitoring_runs"] == 0
        assert metrics.json()["max_concurrent_runs"] == settings.max_concurrent_runs
        assert client.post("/api/v1/ops/backups", headers=headers).status_code == 200
        assert len(list(settings.backup_dir.glob("*/manifest.json"))) == 1
