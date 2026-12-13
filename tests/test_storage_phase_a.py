"""Phase A tests: DuckDB persistence, migrations, model registry, and run storage."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest
from backend.app.core.exceptions import ConflictError, ResourceNotFoundError, StorageError
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.engines.orchestration import UnifiedMonitor
from backend.storage.database import DatabaseManager
from backend.storage.migrations import apply_migrations
from backend.storage.repositories.models import ModelRepository
from backend.storage.repositories.runs import RunRepository


def _contract() -> DataContract:
    return DataContract(
        monitoring_mode=MonitoringMode.FULL,
        record_id_column="record_id",
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
    )


def _sample_report() -> UnifiedMonitor:
    ref = pd.DataFrame(
        {
            "record_id": [f"R-{i}" for i in range(60)],
            "x": [float(i) for i in range(60)],
            "prob": [0.95] * 30 + [0.05] * 30,
            "pred": [1] * 30 + [0] * 30,
            "actual": [0] * 30 + [0] * 30,  # 30 HC false positives
        }
    )
    return UnifiedMonitor().run(ref, ref.copy(), _contract())


def test_db_init_and_migration_idempotency(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "test.duckdb")
    first = apply_migrations(db)
    second = apply_migrations(db)
    assert first == [1]
    assert second == []
    assert db.ping() is True
    db.close()


def test_model_and_version_registration_conflicts_and_not_found(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "models.duckdb")
    apply_migrations(db)
    repo = ModelRepository(db)

    m = repo.create_model(model_id="mdl_1", name="Loan Default", description="Test")
    assert m.model_id == "mdl_1"

    with pytest.raises(ConflictError):
        repo.create_model(model_id="mdl_1", name="Duplicate")

    v = repo.create_version(model_id="mdl_1", version="1.0.0", data_contract=_contract())
    assert v.version == "1.0.0"

    with pytest.raises(ConflictError):
        repo.create_version(model_id="mdl_1", version="1.0.0", data_contract=_contract())

    with pytest.raises(ResourceNotFoundError):
        repo.create_version(model_id="missing", version="1.0.0", data_contract=_contract())

    with pytest.raises(ResourceNotFoundError):
        repo.get_model("missing")
    db.close()


def test_run_persistence_restart_sanitization_and_pagination(tmp_path: Path) -> None:
    db_path = tmp_path / "runs.duckdb"
    db = DatabaseManager(db_path)
    apply_migrations(db)
    m_repo = ModelRepository(db)
    r_repo = RunRepository(db)

    m_repo.create_model(model_id="mdl_a", name="Model A")
    ver = m_repo.create_version(model_id="mdl_a", version="v1", data_contract=_contract())

    report = _sample_report()
    t0 = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
    r1 = r_repo.save_run(
        model_id="mdl_a",
        version_id=ver.version_id,
        report=report,
        reference_fingerprint="sha_ref",
        current_fingerprint="sha_cur_1",
        duration_ms=12.5,
        run_id="run_1",
        created_at=t0,
    )
    r_repo.save_run(
        model_id="mdl_a",
        version_id=ver.version_id,
        report=report,
        reference_fingerprint="sha_ref",
        current_fingerprint="sha_cur_2",
        duration_ms=15.0,
        run_id="run_2",
        created_at=t0 + timedelta(minutes=5),
    )

    # Verify record_id sanitization by default
    top_failures = r1.report_json["model_monitoring"]["current_silent_failures"]["top_failures"]
    assert len(top_failures) > 0
    assert all(f["record_id"] is None for f in top_failures)

    # Close and reopen to verify persistence across restarts
    db.close()
    db2 = DatabaseManager(db_path)
    r_repo2 = RunRepository(db2)

    loaded = r_repo2.get_run("run_1")
    assert loaded.run_id == "run_1"
    json.dumps(loaded.report_json, allow_nan=False)

    page1, total = r_repo2.list_runs(model_id="mdl_a", limit=1, offset=0, sort_order="desc")
    page2, _ = r_repo2.list_runs(model_id="mdl_a", limit=1, offset=1, sort_order="desc")
    assert total == 2
    assert [r.run_id for r in page1] == ["run_2"]
    assert [r.run_id for r in page2] == ["run_1"]

    alerts = r_repo2.get_run_alerts("run_1")
    assert len(alerts) == report.alert_summary.total_alerts
    db2.close()


def test_transaction_rollback_and_db_failure_handling(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "rollback.duckdb")
    apply_migrations(db)
    m_repo = ModelRepository(db)
    m_repo.create_model(model_id="mdl_rb", name="Rollback Test")

    with pytest.raises(StorageError), db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO models (model_id, name, description, task_type, created_at, metadata_json)
            VALUES ('mdl_temp', 'Temp', NULL, 'binary_classification', NOW(), '{}')
            """
        )
        raise RuntimeError("Simulated mid-transaction failure")

    with pytest.raises(ResourceNotFoundError):
        m_repo.get_model("mdl_temp")
    db.close()
