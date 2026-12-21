"""Authentication logging must omit owner credentials and request bodies."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from backend.app.api.routes.auth import logger as auth_logger
from backend.app.core.config import AppSettings
from backend.app.main import create_app
from backend.app.services.ingestion import load_csv
from backend.app.services.ingestion import logger as ingestion_logger
from fastapi.testclient import TestClient
from ml.drift_simulator import generate_all_scenarios
from ml.drift_simulator import logger as simulator_logger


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


def test_dataset_paths_and_contents_are_not_logged(tmp_path: Path) -> None:
    capture = _Capture()
    ingestion_logger.addHandler(capture)
    simulator_logger.addHandler(capture)
    try:
        secret_dir = tmp_path / "private-csv-location"
        secret_dir.mkdir()
        csv_path = secret_dir / "sensitive-upload.csv"
        csv_path.write_text("feature\nprivate-cell-marker\n")
        load_csv(csv_path)
        generate_all_scenarios(tmp_path / "private-synthetic-location")
        serialized = "\n".join(
            record.getMessage() + repr(getattr(record, "context", {})) for record in capture.records
        )
        assert "private-csv-location" not in serialized
        assert "private-synthetic-location" not in serialized
        assert "private-cell-marker" not in serialized
    finally:
        ingestion_logger.removeHandler(capture)
        simulator_logger.removeHandler(capture)
