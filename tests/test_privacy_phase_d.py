"""Authentication logging must omit owner credentials and request bodies."""

from __future__ import annotations

import logging
import os
import traceback
from pathlib import Path

import pandas as pd
import pytest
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


def test_synthetic_dataset_write_failure_does_not_log_private_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = _Capture()
    simulator_logger.addHandler(capture)
    private_root = tmp_path / "private-write-location"

    def fail_csv(_: pd.DataFrame, destination: Path, **__: object) -> None:
        raise OSError(f"cannot write {destination}: private-cell-marker")

    monkeypatch.setattr(pd.DataFrame, "to_csv", fail_csv)
    try:
        with pytest.raises(RuntimeError, match="Synthetic scenario dataset write failed") as error:
            generate_all_scenarios(private_root)
        logged = "\n".join(
            record.getMessage() + repr(getattr(record, "context", {})) for record in capture.records
        )
        assert "Synthetic scenario dataset write failed" in logged
        assert "OSError" in logged
        assert "reference" in logged
        assert "private-write-location" not in logged
        assert "private-cell-marker" not in logged
        rendered = "".join(traceback.format_exception(error.value))
        assert "private-write-location" not in rendered
        assert "private-cell-marker" not in rendered
    finally:
        simulator_logger.removeHandler(capture)


def test_synthetic_manifest_write_failure_does_not_log_private_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = _Capture()
    simulator_logger.addHandler(capture)
    private_root = tmp_path / "private-manifest-location"
    original_write_text = Path.write_text

    def fail_manifest(path: Path, data: str, **kwargs: object) -> int:
        if path.name == "scenario_manifest.json":
            raise OSError(f"cannot write {path}: private-cell-marker")
        return original_write_text(path, data, **kwargs)

    monkeypatch.setattr(Path, "write_text", fail_manifest)
    try:
        with pytest.raises(RuntimeError, match="Synthetic scenario manifest write failed") as error:
            generate_all_scenarios(private_root)
        logged = "\n".join(
            record.getMessage() + repr(getattr(record, "context", {})) for record in capture.records
        )
        assert "Synthetic scenario manifest write failed" in logged
        assert "OSError" in logged
        assert "private-manifest-location" not in logged
        assert "private-cell-marker" not in logged
        rendered = "".join(traceback.format_exception(error.value))
        assert "private-manifest-location" not in rendered
        assert "private-cell-marker" not in rendered
    finally:
        simulator_logger.removeHandler(capture)
