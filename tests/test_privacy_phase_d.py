"""Authentication logging must omit owner credentials and request bodies."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from backend.app.api.routes.auth import logger as auth_logger
from backend.app.core.config import AppSettings
from backend.app.main import create_app
from fastapi.testclient import TestClient


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def test_login_events_do_not_log_credentials(tmp_path: Path) -> None:
    capture = _Capture()
    auth_logger.addHandler(capture)
    try:
        with TestClient(
            create_app(AppSettings(db_path=tmp_path / "privacy.duckdb")),
            base_url="http://localhost",
        ) as client:
            client.post(
                "/auth/login",
                json={
                    "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                    "password": "secret-wrong",
                },
            )
            client.post(
                "/auth/login",
                json={
                    "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                    "password": os.environ["_DRIFTLENS_TEST_PASSWORD"],
                },
            )
        messages = "\n".join(record.getMessage() for record in capture.records)
        assert "Login failed" in messages
        assert "Login succeeded" in messages
        assert "secret-wrong" not in messages
        assert os.environ["_DRIFTLENS_TEST_PASSWORD"] not in messages
        assert os.environ["DRIFTLENS_OWNER_USERNAME"] not in messages
    finally:
        auth_logger.removeHandler(capture)
