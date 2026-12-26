"""Authentication release-gate coverage for every registered API route."""

from __future__ import annotations

import os
import secrets
from dataclasses import replace
from pathlib import Path

import pytest
from backend.app.core.auth import COOKIE_NAME
from backend.app.core.config import AppSettings
from backend.app.main import create_app
from fastapi.testclient import TestClient


def _settings(tmp_path: Path) -> AppSettings:
    return AppSettings(db_path=tmp_path / "auth-gate.duckdb", data_dir=tmp_path / "data")


def _login(client: TestClient, *, cookie: str | None = None) -> None:
    response = client.post(
        "/auth/login",
        headers={"Cookie": cookie} if cookie else None,
        json={
            "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
            "password": os.environ["_DRIFTLENS_TEST_PASSWORD"],
        },
    )
    assert response.status_code == 200


def test_every_nonpublic_route_requires_a_valid_session(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        spec = app.openapi()
        protected = [
            (method.upper(), path)
            for path, operations in spec["paths"].items()
            for method in operations
            if path not in {"/health", "/ready", "/auth/login"}
        ]
        protected += [
            ("GET", path) for path in ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")
        ]
        assert len(protected) >= 17
        for method, path in protected:
            assert client.request(method, path).status_code == 401, (method, path)
            assert (
                client.request(
                    method,
                    path,
                    headers={"Cookie": f"{COOKIE_NAME}={secrets.token_urlsafe(32)}"},
                ).status_code
                == 401
            ), (method, path)
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/ready").json() == {"status": "ready"}


def test_session_rotation_cookie_flags_and_revocation(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        _login(client, cookie=f"{COOKIE_NAME}=attacker-chosen-token")
        first = client.cookies.get(COOKIE_NAME)
        assert first and first != "attacker-chosen-token"
        assert app.state.auth.session("attacker-chosen-token") is None
        _login(client)
        second = client.cookies.get(COOKIE_NAME)
        assert second and second != first
        assert app.state.auth.session(first) is None
        assert (
            client.get("/api/v1/models", headers={"Cookie": f"{COOKIE_NAME}={first}"}).status_code
            == 401
        )
        csrf = client.get("/auth/session")
        assert csrf.status_code == 200
        assert csrf.headers["cache-control"] == "no-store"
        assert (
            client.post(
                "/auth/logout", headers={"X-CSRF-Token": csrf.json()["csrf_token"]}
            ).status_code
            == 204
        )
        assert app.state.auth.session(second) is None

    secure = replace(_settings(tmp_path), db_path=tmp_path / "secure.duckdb", cookie_secure=True)
    with TestClient(create_app(secure), base_url="https://localhost") as client:
        response = client.post(
            "/auth/login",
            json={
                "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                "password": os.environ["_DRIFTLENS_TEST_PASSWORD"],
            },
        )
        cookie = response.headers["set-cookie"].lower()
        assert "secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie


def test_all_authenticated_writes_require_csrf_and_allowed_origin(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        _login(client)
        writes = [
            (method.upper(), path)
            for path, operations in app.openapi()["paths"].items()
            for method in operations
            if method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and path != "/auth/login"
        ]
        assert len(writes) >= 5
        for method, path in writes:
            assert client.request(method, path).status_code == 403, (method, path)
            assert (
                client.request(method, path, headers={"X-CSRF-Token": "wrong"}).status_code == 403
            )
            assert (
                client.request(method, path, headers={"Origin": "https://evil.example"}).status_code
                == 403
            )


def test_invalid_credentials_are_generic_and_restart_revokes_session(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        wrong_user = client.post(
            "/auth/login", json={"username": "unknown", "password": "wrong-password"}
        )
        wrong_password = client.post(
            "/auth/login",
            json={"username": os.environ["DRIFTLENS_OWNER_USERNAME"], "password": "wrong-password"},
        )
        oversized = client.post(
            "/auth/login",
            json={"username": os.environ["DRIFTLENS_OWNER_USERNAME"], "password": "x" * 1025},
        )
        assert wrong_user.status_code == wrong_password.status_code == oversized.status_code == 401
        assert wrong_user.json() == wrong_password.json() == oversized.json()
        _login(client)
        token = client.cookies.get(COOKIE_NAME)
        assert token
    with TestClient(create_app(settings), base_url="http://localhost") as restarted:
        assert (
            restarted.get("/auth/session", headers={"Cookie": f"{COOKIE_NAME}={token}"}).status_code
            == 401
        )


@pytest.mark.parametrize(
    "hash_value", ["$argon2id$invalid", "$argon2i$v=19$m=65536,t=3,p=4$bad$bad", "plaintext"]
)
def test_invalid_owner_hash_fails_at_startup(tmp_path: Path, hash_value: str) -> None:
    settings = replace(_settings(tmp_path), owner_password_hash=hash_value)
    with (
        pytest.raises(ValueError, match="Argon2"),
        TestClient(create_app(settings), base_url="http://localhost"),
    ):
        pass


@pytest.mark.parametrize(
    "origins",
    [[], ["*"], ["http://evil.example"], ["http://localhost:abc"], ["http://localhost:3000/"]],
)
def test_unsafe_cors_origins_fail_closed(tmp_path: Path, origins: list[str]) -> None:
    with pytest.raises(ValueError, match="CORS"):
        create_app(replace(_settings(tmp_path), cors_origins=origins))


def test_invalid_cookie_security_setting_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DRIFTLENS_COOKIE_SECURE", "treu")
    with pytest.raises(ValueError, match="DRIFTLENS_COOKIE_SECURE"):
        AppSettings()
