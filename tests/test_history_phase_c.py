"""Phase C tests: historical monitoring, comparability warnings, and restart persistence."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anyio
import pandas as pd
from backend.app.core.config import AppSettings
from backend.app.main import MaxRequestBodySizeMiddleware, create_app
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.drift import DriftConfig
from backend.app.services.history_service import HistoryService
from backend.engines.orchestration import UnifiedMonitor
from backend.storage.database import DatabaseManager
from backend.storage.migrations import apply_migrations
from backend.storage.repositories.models import ModelRepository
from backend.storage.repositories.runs import RunRepository
from fastapi.testclient import TestClient


def _login(client: TestClient) -> None:
    response = client.post(
        "/auth/login",
        json={
            "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
            "password": os.environ["_DRIFTLENS_TEST_PASSWORD"],
        },
    )
    assert response.status_code == 200
    session = client.get("/auth/session")
    assert session.status_code == 200
    client.headers["X-CSRF-Token"] = session.json()["csrf_token"]


def _contract() -> DataContract:
    return DataContract(
        monitoring_mode=MonitoringMode.FULL,
        record_id_column="record_id",
        numerical_features=["x"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
    )


def _df(n: int = 60, *, actual_val: int | None = 1) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "record_id": [f"R-{i}" for i in range(n)],
            "x": [float(i) for i in range(n)],
            "prob": [0.85] * 30 + [0.15] * 30,
            "pred": [1] * 30 + [0] * 30,
            "actual": [actual_val] * 30 + [0] * 30 if actual_val is not None else [None] * n,
        }
    )


def test_history_chronological_filtering_pagination_and_warnings(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "hist.duckdb")
    apply_migrations(db)
    m_repo = ModelRepository(db)
    r_repo = RunRepository(db)
    hist = HistoryService(db, m_repo)

    m_repo.create_model(model_id="mdl_h", name="Hist Model")
    v1 = m_repo.create_version(model_id="mdl_h", version="1.0", data_contract=_contract())
    v2 = m_repo.create_version(model_id="mdl_h", version="2.0", data_contract=_contract())

    # Empty history
    empty = hist.get_model_history("mdl_h")
    assert empty.total == 0
    assert empty.points == []

    # Save runs across different versions, reference fingerprints, configs, and label coverage
    t0 = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)
    rep_labeled = UnifiedMonitor().run(_df(), _df(), _contract())
    rep_unlabeled = UnifiedMonitor().run(
        _df(), _df(actual_val=None), _contract(), drift_config=DriftConfig(num_bins=5)
    )

    r_repo.save_run(
        model_id="mdl_h",
        version_id=v1.version_id,
        report=rep_labeled,
        reference_fingerprint="ref_sha_1",
        current_fingerprint="cur_sha_1",
        duration_ms=10.0,
        run_id="run_a",
        created_at=t0,
    )
    r_repo.save_run(
        model_id="mdl_h",
        version_id=v2.version_id,
        report=rep_unlabeled,
        reference_fingerprint="ref_sha_2",
        current_fingerprint="cur_sha_2",
        duration_ms=11.0,
        run_id="run_b",
        created_at=t0 + timedelta(minutes=10),
    )

    full_hist = hist.get_model_history("mdl_h", sort_order="asc")
    assert full_hist.total == 2
    assert [p.run_id for p in full_hist.points] == ["run_a", "run_b"]
    assert full_hist.points[1].accuracy is None  # missing labels -> None, never 0.0
    assert full_hist.points[1].current_label_coverage_pct == 0.0
    assert len(full_hist.comparability_warnings) >= 4  # version, ref_fp, config, coverage

    # Version filtering & pagination
    v1_hist = hist.get_model_history("mdl_h", version_id=v1.version_id, limit=1, offset=0)
    assert v1_hist.total == 1
    assert v1_hist.points[0].version == "1.0"
    db.close()


def test_history_endpoint_and_restart_persistence(tmp_path: Path) -> None:
    settings = AppSettings(
        db_path=tmp_path / "restart.duckdb",
        data_dir=tmp_path / "data",
    )
    app1 = create_app(settings)
    with TestClient(app1, base_url="http://localhost") as c1:
        _login(c1)
        res = c1.post(
            "/api/v1/demo/runs",
            json={"scenario_name": "slice_hidden_failure", "model_id": "mdl_r"},
        )
        assert res.status_code == 201
        run_id = res.json()["run_id"]

    # Restart app pointing to same DuckDB file
    app2 = create_app(settings)
    with TestClient(app2, base_url="http://localhost") as c2:
        _login(c2)
        loaded = c2.get(f"/api/v1/runs/{run_id}")
        assert loaded.status_code == 200
        h_resp = c2.get("/api/v1/models/mdl_r/history")
        assert h_resp.status_code == 200
        h_data = h_resp.json()
        assert h_data["total"] == 1
        assert h_data["points"][0]["run_id"] == run_id


def test_body_size_middleware_without_content_length() -> None:
    async def dummy_app(scope, receive, send):
        while True:
            msg = await receive()
            if not msg.get("more_body", False):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.end", "body": b"ok"})

    mw = MaxRequestBodySizeMiddleware(dummy_app, max_body_bytes=10)
    sent_messages = []

    async def run_test() -> None:
        chunks = [
            {"type": "http.request", "body": b"123456", "more_body": True},
            {"type": "http.request", "body": b"789012", "more_body": False},
        ]

        async def receive():
            return chunks.pop(0)

        async def send(msg):
            sent_messages.append(msg)

        # No content-length header!
        await mw({"type": "http", "headers": []}, receive, send)

    anyio.run(run_test)
    assert sent_messages[0]["status"] == 413
