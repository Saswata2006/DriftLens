"""Recovery checks for model, run, and report data."""

from __future__ import annotations

import json
import os
import time

import duckdb
import pytest
from backend.engines.orchestration import UnifiedMonitor
from backend.storage.backup import (
    create_backup,
    expired_backups,
    prune_backups,
    restore_backup,
    verify_backup,
)
from backend.storage.database import DatabaseManager
from backend.storage.migrations import apply_migrations
from backend.storage.repositories.models import ModelRepository
from backend.storage.repositories.runs import RunRepository
from tests.test_history_phase_c import _contract, _df


def test_backup_restore_preserves_database_and_rejects_overwrite(tmp_path):
    source = DatabaseManager(tmp_path / "source.duckdb")
    apply_migrations(source)
    models = ModelRepository(source)
    runs = RunRepository(source)
    models.create_model(model_id="model-1", name="test")
    version = models.create_version(model_id="model-1", version="1.0", data_contract=_contract())
    runs.save_run(
        model_id="model-1",
        version_id=version.version_id,
        report=UnifiedMonitor().run(_df(), _df(), _contract()),
        reference_fingerprint="ref",
        current_fingerprint="cur",
        duration_ms=1.0,
        run_id="run-1",
    )
    artifact = create_backup(source, tmp_path / "backups")
    source.close()

    counts = verify_backup(artifact)
    assert counts["models"] == 1
    assert counts["model_versions"] == 1
    assert counts["monitoring_runs"] == 1
    assert expired_backups(tmp_path / "backups", retention_days=0) == []
    old = time.time() - 10 * 86400
    os.utime(artifact, (old, old))
    assert prune_backups(tmp_path / "backups", retention_days=7) == [artifact]
    assert artifact.exists()
    restored = tmp_path / "recovery" / "restored.duckdb"
    assert restore_backup(artifact, restored) == counts
    with duckdb.connect(str(restored), read_only=True) as conn:
        assert conn.execute("SELECT name FROM models WHERE model_id='model-1'").fetchone() == (
            "test",
        )
        report = conn.execute(
            "SELECT report_json FROM monitoring_runs WHERE run_id='run-1'"
        ).fetchone()
        assert report and "evidence_v2" in report[0]
    with pytest.raises(FileExistsError):
        restore_backup(artifact, restored)


def test_backup_detects_tampering_and_does_not_restore(tmp_path):
    source = DatabaseManager(tmp_path / "source.duckdb")
    apply_migrations(source)
    artifact = create_backup(source, tmp_path / "backups")
    source.close()
    manifest = json.loads((artifact / "manifest.json").read_text())
    first = next(iter(manifest["sha256"]))
    (artifact / first).write_bytes(b"tampered")
    destination = tmp_path / "recovery.duckdb"
    with pytest.raises(ValueError, match="integrity"):
        restore_backup(artifact, destination)
    assert not destination.exists()
