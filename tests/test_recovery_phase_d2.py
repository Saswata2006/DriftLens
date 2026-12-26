"""Failure, integrity, and publication contracts for isolated recovery."""

from __future__ import annotations

import json
import os
import stat
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest
from backend.app.core.auth import MAX_RATE_LIMIT_ADDRESSES, AuthManager
from backend.app.core.config import AppSettings
from backend.app.main import create_app
from backend.storage import backup as backup_module
from backend.storage.backup import create_backup, restore_backup, verify_backup
from backend.storage.database import DatabaseManager
from backend.storage.migrations import apply_migrations
from fastapi.testclient import TestClient


@pytest.fixture
def source(tmp_path: Path) -> DatabaseManager:
    db = DatabaseManager(tmp_path / "source.duckdb")
    apply_migrations(db)
    yield db
    db.close()


def test_failed_export_and_size_limit_leave_no_artifact(
    source: DatabaseManager, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "backups"
    with pytest.raises(ValueError, match="size limit"):
        create_backup(source, root, max_bytes=1)
    assert list(root.iterdir()) == []

    def interrupted(_: Path) -> str:
        raise OSError("interrupted checksum")

    monkeypatch.setattr(backup_module, "_digest", interrupted)
    with pytest.raises(OSError, match="interrupted"):
        create_backup(source, root)
    assert list(root.iterdir()) == []


def test_backup_waits_for_active_write_and_includes_committed_row(
    source: DatabaseManager, tmp_path: Path
) -> None:
    started = threading.Event()
    result: list[Path] = []

    def back_up() -> None:
        started.set()
        result.append(create_backup(source, tmp_path / "backups"))

    with source.transaction() as conn:
        conn.execute(
            "INSERT INTO models VALUES ('concurrent', 'Concurrent', NULL, "
            "'binary_classification', now(), '{}')"
        )
        worker = threading.Thread(target=back_up)
        worker.start()
        assert started.wait(timeout=2)
        worker.join(timeout=0.05)
        assert worker.is_alive()
    worker.join(timeout=5)
    assert not worker.is_alive()
    assert len(result) == 1
    assert verify_backup(result[0])["models"] == 1


def test_verify_rejects_missing_corrupt_and_unsafe_files(
    source: DatabaseManager, tmp_path: Path
) -> None:
    artifact = create_backup(source, tmp_path / "backups")
    assert stat.S_IMODE(artifact.stat().st_mode) == 0o700
    assert stat.S_IMODE((artifact / "manifest.json").stat().st_mode) == 0o600
    manifest = json.loads((artifact / "manifest.json").read_text())
    name = next(iter(manifest["sha256"]))
    path = artifact / name
    original = path.read_bytes()
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="integrity"):
        verify_backup(artifact)
    path.write_bytes(original)
    path.unlink()
    with pytest.raises(ValueError, match="integrity"):
        verify_backup(artifact)
    path.write_bytes(original)

    manifest["sha256"]["export/../../escape"] = "0" * 64
    (artifact / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="unsafe"):
        verify_backup(artifact)


def test_restore_rejects_conflict_and_interrupted_publish(
    source: DatabaseManager, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifact = create_backup(source, tmp_path / "backups")
    destination = tmp_path / "recovery" / "database.duckdb"
    destination.parent.mkdir()
    destination.write_bytes(b"owner data")
    with pytest.raises(FileExistsError):
        restore_backup(artifact, destination)
    assert destination.read_bytes() == b"owner data"
    destination.unlink()

    def failed_publish(_: Path, __: Path) -> None:
        raise OSError("publish interrupted")

    monkeypatch.setattr(backup_module.os, "link", failed_publish)
    with pytest.raises(OSError, match="interrupted"):
        restore_backup(artifact, destination)
    assert not destination.exists()
    assert not list(destination.parent.glob("driftlens-recovery-*"))


def test_backup_endpoint_is_owner_and_csrf_protected_and_counts_outcomes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = replace(
        AppSettings(db_path=tmp_path / "api.duckdb", data_dir=tmp_path / "data"),
        backup_dir=tmp_path / "backups",
        max_backup_bytes=1,
    )
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        assert client.post("/api/v1/ops/backups").status_code == 401
        assert (
            client.post(
                "/auth/login",
                json={
                    "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                    "password": os.environ["_DRIFTLENS_TEST_PASSWORD"],
                },
            ).status_code
            == 200
        )
        assert client.post("/api/v1/ops/backups").status_code == 403
        csrf = client.get("/auth/session").json()["csrf_token"]
        with pytest.raises(ValueError, match="size limit"):
            client.post("/api/v1/ops/backups", headers={"X-CSRF-Token": csrf})
        metrics = client.get("/api/v1/ops/metrics").json()
        assert metrics["backup_outcomes"]["failure"] == 1
        assert metrics["authentication_outcomes"]["success"] == 1
        assert list(settings.backup_dir.iterdir()) == []


def test_rate_limiter_address_state_is_bounded_and_expires(tmp_path: Path) -> None:
    auth = AuthManager(AppSettings(db_path=tmp_path / "auth.duckdb"))
    for index in range(MAX_RATE_LIMIT_ADDRESSES):
        assert auth.allow_login(f"address-{index}")
    assert not auth.allow_login("one-more-address")
    for bucket in auth._attempts.values():
        bucket[0] = time.monotonic() - 61
    assert auth.allow_login("one-more-address")
    assert len(auth._attempts) == 1


def test_flagship_recovery_into_new_application(tmp_path: Path) -> None:
    settings = replace(
        AppSettings(db_path=tmp_path / "live.duckdb", data_dir=tmp_path / "data"),
        backup_dir=tmp_path / "backups",
    )
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        assert (
            client.post(
                "/auth/login",
                json={
                    "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                    "password": os.environ["_DRIFTLENS_TEST_PASSWORD"],
                },
            ).status_code
            == 200
        )
        csrf = client.get("/auth/session").json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}
        snapshots = {}
        for scenario in ("monitoring_performance_degradation", "slice_hidden_failure"):
            response = client.post(
                "/api/v1/demo/runs", json={"scenario_name": scenario}, headers=headers
            )
            assert response.status_code == 201
            run_id = response.json()["run_id"]
            snapshots[run_id] = {
                path: client.get(path).json()
                for path in (
                    f"/api/v1/runs/{run_id}",
                    f"/api/v1/runs/{run_id}/alerts",
                    f"/api/v1/runs/{run_id}/slices",
                )
            }
        models = client.get("/api/v1/models").json()
        model_detail = client.get("/api/v1/models/demo_loan_default").json()
        history = client.get("/api/v1/models/demo_loan_default/history").json()
        runs = client.get("/api/v1/runs").json()
        backup_response = client.post("/api/v1/ops/backups", headers=headers)
        assert backup_response.status_code == 200
        artifact = settings.backup_dir / backup_response.json()["artifact"]
        counts = verify_backup(artifact)
        assert counts["monitoring_runs"] == 2
        assert client.get("/api/v1/ops/metrics").json()["analysis_outcomes"]["success"] == 2

    recovery_started = time.perf_counter()
    recovered = tmp_path / "recovery" / "restored.duckdb"
    assert restore_backup(artifact, recovered) == counts
    restored_seconds = time.perf_counter() - recovery_started
    recovery_settings = replace(settings, db_path=recovered)
    with TestClient(create_app(recovery_settings), base_url="http://localhost") as client:
        assert client.get("/api/v1/runs").status_code == 401
        assert (
            client.post(
                "/auth/login",
                json={
                    "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                    "password": os.environ["_DRIFTLENS_TEST_PASSWORD"],
                },
            ).status_code
            == 200
        )
        assert client.get("/ready").json() == {"status": "ready"}
        assert client.get("/api/v1/models").json() == models
        assert client.get("/api/v1/models/demo_loan_default").json() == model_detail
        assert client.get("/api/v1/models/demo_loan_default/history").json() == history
        assert client.get("/api/v1/runs").json() == runs
        for paths in snapshots.values():
            for path, original in paths.items():
                assert client.get(path).json() == original
    print(
        f"isolated restore seconds={restored_seconds:.2f}; "
        f"restore-to-verified-readiness seconds={time.perf_counter() - recovery_started:.2f}"
    )


def test_monitoring_failure_releases_capacity_and_counts_failure(tmp_path: Path) -> None:
    settings = AppSettings(db_path=tmp_path / "failure.duckdb", data_dir=tmp_path / "data")
    app = create_app(settings)
    with TestClient(app, base_url="http://localhost") as client:
        assert (
            client.post(
                "/auth/login",
                json={
                    "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                    "password": os.environ["_DRIFTLENS_TEST_PASSWORD"],
                },
            ).status_code
            == 200
        )
        csrf = client.get("/auth/session").json()["csrf_token"]

        def fail_run(**_: object) -> None:
            raise RuntimeError("synthetic failure")

        app.state.monitoring_service._run_and_persist = fail_run
        with pytest.raises(RuntimeError, match="synthetic failure"):
            client.post(
                "/api/v1/demo/runs",
                json={"scenario_name": "monitoring_performance_degradation"},
                headers={"X-CSRF-Token": csrf},
            )
        metrics = client.get("/api/v1/ops/metrics").json()
        assert metrics["active_monitoring_runs"] == 0
        assert metrics["analysis_outcomes"]["failure"] == 1
