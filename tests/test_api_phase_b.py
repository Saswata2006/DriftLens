"""Phase B tests: FastAPI REST API, upload safeguards, concurrency, and demo runs."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pandas as pd
from backend.app.core.config import AppSettings
from backend.app.main import create_app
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


def _make_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def _sample_df(n: int = 60, *, prob: float = 0.85, actual_val: int | None = 1) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "record_id": [f"ID-{i}" for i in range(n)],
            "x": [float(i) for i in range(n)],
            "cat": ["A" if i % 2 == 0 else "B" for i in range(n)],
            "prob": [prob] * n,
            "pred": [1 if prob >= 0.5 else 0] * n,
            "actual": [actual_val] * n if actual_val is not None else [None] * n,
        }
    )


def _contract_dict() -> dict:
    return {
        "monitoring_mode": "full",
        "record_id_column": "record_id",
        "numerical_features": ["x"],
        "categorical_features": ["cat"],
        "probability_column": "prob",
        "prediction_column": "pred",
        "ground_truth_column": "actual",
    }


def test_health_ready_models_and_runs_lifecycle(tmp_path: Path) -> None:
    settings = AppSettings(
        db_path=tmp_path / "api.duckdb",
        data_dir=tmp_path / "data",
        max_file_size_bytes=5 * 1024 * 1024,
        max_combined_upload_bytes=10 * 1024 * 1024,
        max_request_body_bytes=12 * 1024 * 1024,
    )
    app = create_app(settings)
    with TestClient(app, base_url="http://localhost") as client:
        _login(client)
        assert client.get("/health").status_code == 200
        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json() == {"status": "ready"}

        # Register model & version
        m_resp = client.post(
            "/api/v1/models",
            json={"model_id": "mdl_api", "name": "Loan Model"},
        )
        assert m_resp.status_code == 201
        dup_m = client.post("/api/v1/models", json={"model_id": "mdl_api", "name": "Dup"})
        assert dup_m.status_code == 409

        v_resp = client.post(
            "/api/v1/models/mdl_api/versions",
            json={"version": "1.0.0", "data_contract": _contract_dict()},
        )
        assert v_resp.status_code == 201
        version_id = v_resp.json()["version_id"]
        assert (
            client.post(
                "/api/v1/models/mdl_api/versions",
                json={"version": "1.0.0", "data_contract": _contract_dict()},
            ).status_code
            == 409
        )
        assert client.get("/api/v1/models/unknown").status_code == 404

        # Upload monitoring run (including degraded current -> 201)
        ref_bytes = _make_csv_bytes(_sample_df(60, prob=0.85, actual_val=1))
        cur_bytes = _make_csv_bytes(_sample_df(60, prob=0.95, actual_val=0))  # 0% acc -> critical!
        before_tmp = set(Path(tempfile.gettempdir()).glob("driftlens_*.csv"))

        run_resp = client.post(
            "/api/v1/runs",
            data={"version_id": version_id},
            files={
                "reference_file": ("ref.csv", ref_bytes, "text/csv"),
                "current_file": ("cur.csv", cur_bytes, "text/csv"),
            },
        )
        assert run_resp.status_code == 201
        run_data = run_resp.json()
        run_id = run_data["run_id"]
        assert run_data["overall_status"] in ("action_required", "critical")

        # Verify temp files cleaned up
        after_tmp = set(Path(tempfile.gettempdir()).glob("driftlens_*.csv"))
        assert after_tmp == before_tmp

        # Inspect run, alerts, slices
        assert client.get(f"/api/v1/runs/{run_id}").status_code == 200
        assert client.get(f"/api/v1/runs/{run_id}/alerts").status_code == 200
        assert client.get(f"/api/v1/runs/{run_id}/slices").status_code == 200
        assert client.get("/api/v1/runs").json()["total"] == 1

        # Unlabeled current -> 201 limited_visibility
        unlabeled_bytes = _make_csv_bytes(_sample_df(60, prob=0.85, actual_val=None))
        un_resp = client.post(
            "/api/v1/runs",
            data={"version_id": version_id},
            files={
                "reference_file": ("ref.csv", ref_bytes, "text/csv"),
                "current_file": ("unlabeled.csv", unlabeled_bytes, "text/csv"),
            },
        )
        assert un_resp.status_code == 201
        assert un_resp.json()["overall_status"] == "limited_visibility"


def test_upload_security_limits_errors_and_concurrency(tmp_path: Path) -> None:
    settings = AppSettings(
        db_path=tmp_path / "sec.duckdb",
        data_dir=tmp_path / "data",
        max_file_size_bytes=500,
        max_combined_upload_bytes=900,
        max_request_body_bytes=1500,
        max_concurrent_runs=1,
    )
    app = create_app(settings)
    with TestClient(app, base_url="http://localhost") as client:
        _login(client)
        client.post("/api/v1/models", json={"model_id": "mdl_sec", "name": "Sec"})
        v_resp = client.post(
            "/api/v1/models/mdl_sec/versions",
            json={"version": "v1", "data_contract": _contract_dict()},
        )
        vid = v_resp.json()["version_id"]

        # 1. Non-CSV upload rejected (422)
        bad_ext = client.post(
            "/api/v1/runs",
            data={"version_id": vid},
            files={
                "reference_file": ("../../etc/passwd.txt", b"a,b\n1,2\n", "text/plain"),
                "current_file": ("cur.csv", b"a,b\n1,2\n", "text/csv"),
            },
        )
        assert bad_ext.status_code == 422

        # 2. Oversized request body (413)
        big_bytes = b"record_id,x,cat,prob,pred,actual\n" + (b"R,1.0,A,0.5,1,1\n" * 120)
        small_csv = b"record_id,x,cat,prob,pred,actual\nR,1,A,0.5,1,1\n"
        too_big = client.post(
            "/api/v1/runs",
            data={"version_id": vid},
            files={
                "reference_file": ("ref.csv", big_bytes, "text/csv"),
                "current_file": ("cur.csv", small_csv, "text/csv"),
            },
        )
        assert too_big.status_code == 413
        assert "error" in too_big.json()

        # 3. Blocking data quality failure -> 422
        small_ref = _make_csv_bytes(_sample_df(5, prob=0.8, actual_val=1))
        bad_cur = _sample_df(5, prob=1.5, actual_val=1)  # prob > 1.0!
        bad_cur_bytes = _make_csv_bytes(bad_cur)
        qual_fail = client.post(
            "/api/v1/runs",
            data={"version_id": vid},
            files={
                "reference_file": ("ref.csv", small_ref, "text/csv"),
                "current_file": ("cur.csv", bad_cur_bytes, "text/csv"),
            },
        )
        assert qual_fail.status_code == 422

        # 4. Concurrency limit -> 503
        app.state.gate.acquire()
        try:
            busy = client.post(
                "/api/v1/runs",
                data={"version_id": vid},
                files={
                    "reference_file": ("ref.csv", small_ref, "text/csv"),
                    "current_file": ("cur.csv", small_ref, "text/csv"),
                },
            )
            assert busy.status_code == 503
        finally:
            app.state.gate.release()


def test_demo_scenarios_allowlist_and_execution(tmp_path: Path) -> None:
    settings = AppSettings(
        db_path=tmp_path / "demo.duckdb",
        data_dir=tmp_path / "data",
    )
    app = create_app(settings)
    with TestClient(app, base_url="http://localhost") as client:
        _login(client)
        sc = client.get("/api/v1/demo/scenarios")
        assert sc.status_code == 200
        names = {s["name"] for s in sc.json()["scenarios"]}
        assert len(names) == 14
        assert "slice_hidden_failure" in names

        # Unknown scenario -> 404
        assert (
            client.post("/api/v1/demo/runs", json={"scenario_name": "../etc/passwd"}).status_code
            == 404
        )

        # Valid demo run -> 201 and strict JSON
        demo_resp = client.post("/api/v1/demo/runs", json={"scenario_name": "current_stable"})
        assert demo_resp.status_code == 201
        json.dumps(demo_resp.json(), allow_nan=False)

        # Readiness reports 503 when database check fails
        original_ping = app.state.db.ping
        app.state.db.ping = lambda: False
        try:
            not_ready = client.get("/ready")
            assert not_ready.status_code == 503
            assert not_ready.json()["error"]["code"] == "not_ready"
        finally:
            app.state.db.ping = original_ping
