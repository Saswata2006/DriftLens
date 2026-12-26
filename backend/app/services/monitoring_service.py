"""Monitoring execution service with upload safeguards, concurrency limits, and demo runner."""

from __future__ import annotations

import hashlib
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import anyio
from fastapi import HTTPException, UploadFile
from ml.drift_simulator import (
    DAY3_MONITORING_SCENARIOS,
    DAY4_SLICE_SCENARIOS,
    DEFAULT_SCENARIOS,
    ScenarioSpec,
    generate_all_scenarios,
    get_loan_default_contract,
)

from backend.app.core.config import AppSettings
from backend.app.core.exceptions import (
    CapacityExceededError,
    FileSizeLimitError,
    ResourceNotFoundError,
)
from backend.app.core.metrics import OperationalMetrics
from backend.app.schemas.alerts import AlertConfig, OverallMonitoringStatus
from backend.app.schemas.api import (
    DemoScenarioInfo,
    MonitoringRunDetailResponse,
    MonitoringRunListResponse,
    MonitoringRunSummaryResponse,
    RunAlertsResponse,
    RunSlicesResponse,
)
from backend.app.schemas.drift import DriftConfig
from backend.app.schemas.monitoring import MonitoringConfig
from backend.app.schemas.slices import SliceConfig
from backend.app.services.ingestion import IngestionConfig, load_reference_and_current
from backend.engines.orchestration import UnifiedMonitor
from backend.storage.repositories.models import ModelRepository
from backend.storage.repositories.runs import (
    MonitoringRunRecord,
    MonitoringRunSummaryRecord,
    RunRepository,
)

DEMO_SCENARIO_ALLOWLIST: dict[str, ScenarioSpec] = {
    spec.name: spec
    for spec in (*DEFAULT_SCENARIOS, *DAY3_MONITORING_SCENARIOS, *DAY4_SLICE_SCENARIOS)
    if spec.name != "reference"
}


class RunConcurrencyGate:
    """Thread-safe non-blocking concurrency gate for monitoring executions."""

    def __init__(self, max_concurrent: int = 1) -> None:
        self._max = max(1, max_concurrent)
        self._active = 0
        self._lock = threading.Lock()

    @property
    def active_runs(self) -> int:
        with self._lock:
            return self._active

    @property
    def max_concurrent_runs(self) -> int:
        return self._max

    def acquire(self) -> None:
        with self._lock:
            if self._active >= self._max:
                raise CapacityExceededError(
                    f"Monitoring capacity exceeded ({self._active}/{self._max} active runs). "
                    "Retry shortly."
                )
            self._active += 1

    def release(self) -> None:
        with self._lock:
            if self._active > 0:
                self._active -= 1


def _to_run_summary(rec: MonitoringRunSummaryRecord) -> MonitoringRunSummaryResponse:
    return MonitoringRunSummaryResponse(
        run_id=rec.run_id,
        model_id=rec.model_id,
        version_id=rec.version_id,
        created_at=rec.created_at,
        execution_status=rec.execution_status,
        overall_status=rec.overall_status,
        reference_row_count=rec.reference_row_count,
        current_row_count=rec.current_row_count,
        reference_fingerprint=rec.reference_fingerprint,
        current_fingerprint=rec.current_fingerprint,
        schema_version=rec.schema_version,
        duration_ms=rec.duration_ms,
        error_message=rec.error_message,
    )


def _to_run_detail(rec: MonitoringRunRecord) -> MonitoringRunDetailResponse:
    return MonitoringRunDetailResponse(
        **_to_run_summary(rec).model_dump(),
        data_contract=rec.data_contract_json,
        configs=rec.configs_json,
        report=rec.report_json,
    )


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


async def _stream_upload_to_temp(
    upload: UploadFile,
    *,
    max_file_bytes: int,
) -> tuple[Path, str, int]:
    """Stream an untrusted UploadFile into a safe temp CSV while enforcing byte limits."""
    raw_name = Path(upload.filename or "").name
    if not raw_name.lower().endswith(".csv"):
        raise HTTPException(
            status_code=422,
            detail="Only .csv file uploads are supported.",
        )

    hasher = hashlib.sha256()
    total_bytes = 0
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix="driftlens_", suffix=".csv", delete=False
        ) as tmp:
            tmp_path = Path(tmp.name)
            while chunk := await upload.read(65536):
                total_bytes += len(chunk)
                if total_bytes > max_file_bytes:
                    raise FileSizeLimitError(
                        f"Uploaded file exceeds max_file_size_bytes ({max_file_bytes})."
                    )
                hasher.update(chunk)
                tmp.write(chunk)
            tmp.flush()
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise

    return tmp_path, hasher.hexdigest(), total_bytes


class MonitoringService:
    """Coordinates CSV ingestion, analytical execution, persistence, and demo runs."""

    def __init__(
        self,
        *,
        model_repo: ModelRepository,
        run_repo: RunRepository,
        settings: AppSettings,
        gate: RunConcurrencyGate,
        metrics: OperationalMetrics | None = None,
    ) -> None:
        self._model_repo = model_repo
        self._run_repo = run_repo
        self._settings = settings
        self._gate = gate
        self._metrics = metrics

    async def execute_upload_run(
        self,
        *,
        version_id: str,
        reference_file: UploadFile,
        current_file: UploadFile,
        drift_config: DriftConfig | None = None,
        monitoring_config: MonitoringConfig | None = None,
        slice_config: SliceConfig | None = None,
        alert_config: AlertConfig | None = None,
    ) -> MonitoringRunDetailResponse:
        version_rec = self._model_repo.get_version_by_id(version_id)
        self._gate.acquire()
        ref_path: Path | None = None
        cur_path: Path | None = None
        try:
            with anyio.fail_after(self._settings.upload_timeout_seconds):
                ref_path, ref_sha, ref_bytes = await _stream_upload_to_temp(
                    reference_file, max_file_bytes=self._settings.max_file_size_bytes
                )
                cur_path, cur_sha, cur_bytes = await _stream_upload_to_temp(
                    current_file, max_file_bytes=self._settings.max_file_size_bytes
                )
            if (ref_bytes + cur_bytes) > self._settings.max_combined_upload_bytes:
                raise FileSizeLimitError("Combined upload size exceeds configured limit.")

            result = await anyio.to_thread.run_sync(
                lambda: self._run_and_persist(
                    model_id=version_rec.model_id,
                    version_id=version_rec.version_id,
                    contract=version_rec.data_contract,
                    ref_path=ref_path,
                    cur_path=cur_path,
                    ref_sha=ref_sha,
                    cur_sha=cur_sha,
                    drift_config=drift_config,
                    monitoring_config=monitoring_config,
                    slice_config=slice_config,
                    alert_config=alert_config,
                )
            )
            if self._metrics is not None:
                self._metrics.analysis("success")
            return result
        except BaseException:
            if self._metrics is not None:
                self._metrics.analysis("failure")
            raise
        finally:
            if ref_path is not None:
                ref_path.unlink(missing_ok=True)
            if cur_path is not None:
                cur_path.unlink(missing_ok=True)
            self._gate.release()

    def _run_and_persist(
        self,
        *,
        model_id: str,
        version_id: str,
        contract: Any,
        ref_path: Path,
        cur_path: Path,
        ref_sha: str,
        cur_sha: str,
        drift_config: DriftConfig | None = None,
        monitoring_config: MonitoringConfig | None = None,
        slice_config: SliceConfig | None = None,
        alert_config: AlertConfig | None = None,
    ) -> MonitoringRunDetailResponse:
        t0 = time.perf_counter()
        ing_cfg = IngestionConfig(
            max_file_size_bytes=self._settings.max_file_size_bytes,
            max_rows=self._settings.max_rows,
            max_columns=self._settings.max_columns,
            max_field_size_chars=self._settings.max_field_size_chars,
            max_cells=self._settings.max_cells,
            max_estimated_dataframe_bytes=self._settings.max_estimated_dataframe_bytes,
        )
        ref_df, cur_df = load_reference_and_current(
            ref_path,
            cur_path,
            contract,
            config=ing_cfg,
            current_include_ground_truth=False,
        )
        report = UnifiedMonitor().run(
            ref_df,
            cur_df,
            contract,
            drift_config=drift_config,
            monitoring_config=monitoring_config,
            slice_config=slice_config,
            alert_config=alert_config,
        )
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        if report.overall_status == OverallMonitoringStatus.INVALID_INPUT:
            errors = [err.message for err in report.current_quality.blocking_errors] + [
                err.message for err in report.reference_quality.blocking_errors
            ]
            raise HTTPException(
                status_code=422,
                detail=f"Blocking data quality validation failed: {errors[:5]}",
            )

        rec = self._run_repo.save_run(
            model_id=model_id,
            version_id=version_id,
            report=report,
            reference_fingerprint=ref_sha,
            current_fingerprint=cur_sha,
            duration_ms=duration_ms,
        )
        if self._metrics is not None:
            self._metrics.analysis(str(report.overall_status.value))
        return _to_run_detail(rec)

    def list_demo_scenarios(self) -> list[DemoScenarioInfo]:
        return [
            DemoScenarioInfo(
                name=spec.name,
                description=spec.description,
                row_count=spec.row_count,
                is_synthetic=True,
            )
            for spec in DEMO_SCENARIO_ALLOWLIST.values()
        ]

    async def execute_demo_run(
        self,
        *,
        scenario_name: str,
        model_id: str | None = None,
        version_id: str | None = None,
    ) -> MonitoringRunDetailResponse:
        spec = DEMO_SCENARIO_ALLOWLIST.get(scenario_name)
        if spec is None:
            raise ResourceNotFoundError(
                f"Unknown demo scenario '{scenario_name}'. "
                f"Allowed: {sorted(DEMO_SCENARIO_ALLOWLIST.keys())}"
            )

        data_dir = self._settings.data_dir
        ref_path = data_dir / "reference/loan_reference.csv"
        cur_path = data_dir / spec.relative_path
        if not ref_path.exists() or not cur_path.exists():
            await anyio.to_thread.run_sync(
                lambda: generate_all_scenarios(
                    data_dir, include_monitoring_scenarios=True, include_slice_scenarios=True
                )
            )

        # Resolve or create default demo model & version
        if version_id is not None:
            ver_rec = self._model_repo.get_version_by_id(version_id)
            resolved_model_id = ver_rec.model_id
            resolved_version_id = ver_rec.version_id
            contract = ver_rec.data_contract
        else:
            resolved_model_id = model_id or "demo_loan_default"
            try:
                self._model_repo.get_model(resolved_model_id)
            except ResourceNotFoundError:
                self._model_repo.create_model(
                    model_id=resolved_model_id,
                    name="Synthetic Loan Default Demo",
                    description="Auto-registered synthetic demo monitoring model.",
                )
            versions = self._model_repo.list_versions(resolved_model_id)
            if versions:
                resolved_version_id = versions[0].version_id
                contract = versions[0].data_contract
            else:
                contract = get_loan_default_contract()
                ver_rec = self._model_repo.create_version(
                    model_id=resolved_model_id,
                    version="1.0.0",
                    data_contract=contract,
                )
                resolved_version_id = ver_rec.version_id

        self._gate.acquire()
        try:
            ref_sha = _sha256_file(ref_path)
            cur_sha = _sha256_file(cur_path)
            result = await anyio.to_thread.run_sync(
                lambda: self._run_and_persist(
                    model_id=resolved_model_id,
                    version_id=resolved_version_id,
                    contract=contract,
                    ref_path=ref_path,
                    cur_path=cur_path,
                    ref_sha=ref_sha,
                    cur_sha=cur_sha,
                )
            )
            if self._metrics is not None:
                self._metrics.analysis("success")
            return result
        except BaseException:
            if self._metrics is not None:
                self._metrics.analysis("failure")
            raise
        finally:
            self._gate.release()

    def list_runs(
        self,
        *,
        model_id: str | None = None,
        version_id: str | None = None,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> MonitoringRunListResponse:
        items, total = self._run_repo.list_runs(
            model_id=model_id,
            version_id=version_id,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return MonitoringRunListResponse(
            items=[_to_run_summary(r) for r in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_run_detail(self, run_id: str) -> MonitoringRunDetailResponse:
        return _to_run_detail(self._run_repo.get_run(run_id))

    def get_run_alerts(self, run_id: str) -> RunAlertsResponse:
        rec = self._run_repo.get_run(run_id)
        alerts = self._run_repo.get_run_alerts(run_id)
        summary = rec.report_json.get("alert_summary", {})
        return RunAlertsResponse(
            run_id=run_id,
            total_alerts=int(summary.get("total_alerts", len(alerts))),
            counts_by_severity=summary.get("counts_by_severity", {}),
            slice_alerts_truncated=bool(summary.get("slice_alerts_truncated", False)),
            alerts=[a.model_dump(mode="json") for a in alerts],
        )

    def get_run_slices(self, run_id: str) -> RunSlicesResponse:
        rec = self._run_repo.get_run(run_id)
        return RunSlicesResponse(
            run_id=run_id,
            slice_analysis=rec.report_json.get("slice_analysis"),
        )
