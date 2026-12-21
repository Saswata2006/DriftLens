"""Independent DNS-rebinding Host-header regression tests."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest
from backend.app.core.config import AppSettings
from backend.app.main import create_app
from fastapi.testclient import TestClient


def test_host_allowlist_precedes_public_and_authenticated_routes(tmp_path: Path) -> None:
    settings = AppSettings(db_path=tmp_path / "hosts.duckdb")
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        for host in ("localhost", "127.0.0.1", "[::1]", "localhost:8000", "[::1]:8000"):
            assert client.get("/health", headers={"Host": host}).status_code == 200
        assert client.get("/api/v1/models", headers={"Host": "localhost"}).status_code == 401
        assert (
            client.post(
                "/auth/login",
                headers={"Host": "localhost"},
                json={
                    "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                    "password": os.environ["_DRIFTLENS_TEST_PASSWORD"],
                },
            ).status_code
            == 200
        )
        assert client.get("/api/v1/models", headers={"Host": "localhost"}).status_code == 200
        for host in (
            "evil.example",
            "evil.example:8000",
            "localhost.evil.example",
            "localhost:99999",
            "localhost:abc",
            "localhost/path",
            "*",
            "",
        ):
            assert client.get("/health", headers={"Host": host}).status_code == 400
            assert client.get("/api/v1/models", headers={"Host": host}).status_code == 400
        assert (
            client.get(
                "/health", headers=[("Host", "localhost"), ("Host", "evil.example")]
            ).status_code
            == 400
        )
        assert (
            client.options(
                "/api/v1/models",
                headers={"Host": "evil.example", "Origin": "http://localhost:3000"},
            ).status_code
            == 400
        )


def test_compose_internal_host_and_testclient_default(tmp_path: Path) -> None:
    settings = replace(
        AppSettings(db_path=tmp_path / "compose.duckdb"),
        allowed_hosts=["localhost", "127.0.0.1", "[::1]", "backend"],
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 400  # TestClient uses Host: testserver.
        assert client.get("/health", headers={"Host": "backend:8000"}).status_code == 200


@pytest.mark.parametrize(
    "hosts", [[], ["*"], ["*.example.com"], ["evil.example"], ["localhost:8000"]]
)
def test_unsafe_allowed_host_configuration_fails_closed(tmp_path: Path, hosts: list[str]) -> None:
    settings = replace(AppSettings(db_path=tmp_path / "blocked.duckdb"), allowed_hosts=hosts)
    with pytest.raises(ValueError, match="Allowed hosts"):
        create_app(settings)
