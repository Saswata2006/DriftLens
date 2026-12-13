"""Monitoring run, metrics, and alert persistence repository backed by DuckDB."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from backend.app.core.exceptions import ResourceNotFoundError
from backend.app.schemas.alerts import ALERT_SEVERITY_RANK, Alert
from backend.app.schemas.report import UnifiedMonitoringReport
from backend.storage.database import DatabaseManager

ALLOWED_RUN_SORT_FIELDS: dict[str, str] = {
    "created_at": "created_at",
    "overall_status": "overall_status",
    "duration_ms": "duration_ms",
    "run_id": "run_id",
}


@dataclass(frozen=True)
class MonitoringRunSummaryRecord:
    run_id: str
    model_id: str
    version_id: str
    created_at: datetime
    execution_status: str
    overall_status: str
    reference_row_count: int
    current_row_count: int
    reference_fingerprint: str
    current_fingerprint: str
    schema_version: str
    duration_ms: float
    error_message: str | None


@dataclass(frozen=True)
class MonitoringRunRecord(MonitoringRunSummaryRecord):
    data_contract_json: dict[str, Any]
    configs_json: dict[str, Any]
    report_json: dict[str, Any]


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def sanitize_report_for_persistence(
    report: UnifiedMonitoringReport,
    *,
    include_record_ids: bool = False,
) -> dict[str, Any]:
    """Convert a report to strict JSON and strip potentially identifying record IDs by default."""
    payload = report.to_json_dict()
    if include_record_ids:
        return payload

    def _strip_sf(sf_dict: dict[str, Any] | None) -> None:
        if not sf_dict:
            return
        for rec in sf_dict.get("top_failures", []):
            rec["record_id"] = None

    mm = payload.get("model_monitoring") or {}
    _strip_sf(mm.get("reference_silent_failures"))
    _strip_sf(mm.get("current_silent_failures"))

    sa = payload.get("slice_analysis") or {}
    for ev in sa.get("all_evaluations", []):
        _strip_sf(ev.get("current_silent_failures"))
    for rs in sa.get("ranked_slices", []):
        _strip_sf((rs.get("evaluation") or {}).get("current_silent_failures"))

    return payload


class RunRepository:
    """Atomic DuckDB repository for monitoring runs, derived metrics, and alerts."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def save_run(
        self,
        *,
        model_id: str,
        version_id: str,
        report: UnifiedMonitoringReport,
        reference_fingerprint: str,
        current_fingerprint: str,
        duration_ms: float,
        execution_status: str = "completed",
        error_message: str | None = None,
        run_id: str | None = None,
        created_at: datetime | None = None,
        include_record_ids: bool = False,
    ) -> MonitoringRunRecord:
        """Persist run, derived metrics, and alerts atomically in a single transaction."""
        resolved_run_id = run_id or f"run_{uuid.uuid4().hex[:12]}"
        now = created_at or datetime.now(tz=UTC)

        sanitized_report = sanitize_report_for_persistence(
            report, include_record_ids=include_record_ids
        )
        configs_payload = {
            "drift_config": report.drift_config.model_dump(mode="json"),
            "monitoring_config": report.monitoring_config.model_dump(mode="json"),
            "slice_config": report.slice_config.model_dump(mode="json"),
            "alert_config": report.alert_config.model_dump(mode="json"),
        }
        contract_payload = report.data_contract.model_dump(mode="json")

        mm = report.model_monitoring
        cur_perf = mm.current_performance
        cur_cal = mm.current_calibration
        cur_sf = mm.current_silent_failures
        in_drift = report.input_drift
        alerts = report.alert_summary
        counts = alerts.counts_by_severity

        with self._db.transaction() as conn:
            ver = conn.execute(
                "SELECT 1 FROM model_versions WHERE version_id = ? AND model_id = ?",
                [version_id, model_id],
            ).fetchone()
            if ver is None:
                raise ResourceNotFoundError(
                    f"Model version '{version_id}' for model '{model_id}' not found."
                )

            conn.execute(
                """
                INSERT INTO monitoring_runs (
                    run_id, model_id, version_id, created_at, execution_status, overall_status,
                    reference_row_count, current_row_count, reference_fingerprint,
                    current_fingerprint, data_contract_json, configs_json, schema_version,
                    report_json, duration_ms, error_message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    resolved_run_id,
                    model_id,
                    version_id,
                    now,
                    execution_status,
                    report.overall_status.value,
                    report.reference_quality.row_count,
                    report.current_quality.row_count,
                    reference_fingerprint,
                    current_fingerprint,
                    json.dumps(contract_payload),
                    json.dumps(configs_payload),
                    report.schema_version,
                    json.dumps(sanitized_report, allow_nan=False),
                    float(duration_ms),
                    error_message,
                ],
            )

            conn.execute(
                """
                INSERT INTO run_metrics (
                    run_id, model_id, version_id, created_at, overall_status,
                    evaluated_features, drifted_features, drift_share,
                    reference_label_coverage_pct, current_label_coverage_pct,
                    accuracy, f1_score, roc_auc, brier_score, log_loss, ece, mce,
                    high_confidence_error_rate, high_confidence_incorrect_count,
                    alert_info_count, alert_warning_count, alert_high_count,
                    alert_critical_count, total_alerts
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    resolved_run_id,
                    model_id,
                    version_id,
                    now,
                    report.overall_status.value,
                    in_drift.evaluated_features if in_drift else None,
                    in_drift.drifted_features if in_drift else None,
                    in_drift.drift_share if in_drift else None,
                    mm.reference_label_coverage_pct,
                    mm.current_label_coverage_pct,
                    cur_perf.accuracy if cur_perf else None,
                    cur_perf.f1_score if cur_perf else None,
                    cur_perf.roc_auc if cur_perf else None,
                    cur_perf.brier_score if cur_perf else None,
                    cur_perf.log_loss if cur_perf else None,
                    cur_cal.ece if cur_cal else None,
                    cur_cal.mce if cur_cal else None,
                    cur_sf.high_confidence_error_rate if cur_sf else None,
                    cur_sf.high_confidence_incorrect_count if cur_sf else None,
                    int(counts.get("info", 0)),
                    int(counts.get("warning", 0)),
                    int(counts.get("high", 0)),
                    int(counts.get("critical", 0)),
                    int(alerts.total_alerts),
                ],
            )

            for alert in alerts.alerts:
                row_pk = f"{resolved_run_id}:{alert.alert_id}"
                conn.execute(
                    """
                    INSERT INTO run_alerts (
                        id, run_id, alert_id, alert_type, severity, affected_entity,
                        metric_name, observed_value_json, reference_value_json,
                        threshold_json, evidence_summary, sample_support, recommended_action
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        row_pk,
                        resolved_run_id,
                        alert.alert_id,
                        alert.alert_type.value,
                        alert.severity.value,
                        alert.affected_entity,
                        alert.metric_name,
                        json.dumps(alert.observed_value, allow_nan=False),
                        json.dumps(alert.reference_value, allow_nan=False),
                        json.dumps(alert.threshold, allow_nan=False),
                        alert.evidence_summary,
                        alert.sample_support,
                        alert.recommended_action,
                    ],
                )

        return MonitoringRunRecord(
            run_id=resolved_run_id,
            model_id=model_id,
            version_id=version_id,
            created_at=now,
            execution_status=execution_status,
            overall_status=report.overall_status.value,
            reference_row_count=report.reference_quality.row_count,
            current_row_count=report.current_quality.row_count,
            reference_fingerprint=reference_fingerprint,
            current_fingerprint=current_fingerprint,
            schema_version=report.schema_version,
            duration_ms=float(duration_ms),
            error_message=error_message,
            data_contract_json=contract_payload,
            configs_json=configs_payload,
            report_json=sanitized_report,
        )

    def get_run(self, run_id: str) -> MonitoringRunRecord:
        with self._db.read_connection() as conn:
            row = conn.execute(
                """
                SELECT run_id, model_id, version_id, created_at, execution_status, overall_status,
                       reference_row_count, current_row_count, reference_fingerprint,
                       current_fingerprint, data_contract_json, configs_json, schema_version,
                       report_json, duration_ms, error_message
                FROM monitoring_runs WHERE run_id = ?
                """,
                [run_id],
            ).fetchone()
        if row is None:
            raise ResourceNotFoundError(f"Monitoring run '{run_id}' not found.")
        return MonitoringRunRecord(
            run_id=row[0],
            model_id=row[1],
            version_id=row[2],
            created_at=_to_utc(row[3]),
            execution_status=row[4],
            overall_status=row[5],
            reference_row_count=row[6],
            current_row_count=row[7],
            reference_fingerprint=row[8],
            current_fingerprint=row[9],
            data_contract_json=json.loads(row[10]),
            configs_json=json.loads(row[11]),
            schema_version=row[12],
            report_json=json.loads(row[13]),
            duration_ms=float(row[14]),
            error_message=row[15],
        )

    def list_runs(
        self,
        *,
        model_id: str | None = None,
        version_id: str | None = None,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[MonitoringRunSummaryRecord], int]:
        col = ALLOWED_RUN_SORT_FIELDS.get(sort_by)
        if col is None:
            raise ValueError(f"Unsupported sort field: '{sort_by}'")
        direction = "DESC" if sort_order.lower() == "desc" else "ASC"

        clauses: list[str] = []
        params: list[Any] = []
        if model_id is not None:
            clauses.append("model_id = ?")
            params.append(model_id)
        if version_id is not None:
            clauses.append("version_id = ?")
            params.append(version_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with self._db.read_connection() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) FROM monitoring_runs {where_sql}", params
            ).fetchone()
            total = int(total_row[0]) if total_row else 0
            rows = conn.execute(
                f"""
                SELECT run_id, model_id, version_id, created_at, execution_status, overall_status,
                       reference_row_count, current_row_count, reference_fingerprint,
                       current_fingerprint, schema_version, duration_ms, error_message
                FROM monitoring_runs
                {where_sql}
                ORDER BY {col} {direction}, run_id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()

        items = [
            MonitoringRunSummaryRecord(
                run_id=r[0],
                model_id=r[1],
                version_id=r[2],
                created_at=_to_utc(r[3]),
                execution_status=r[4],
                overall_status=r[5],
                reference_row_count=r[6],
                current_row_count=r[7],
                reference_fingerprint=r[8],
                current_fingerprint=r[9],
                schema_version=r[10],
                duration_ms=float(r[11]),
                error_message=r[12],
            )
            for r in rows
        ]
        return items, total

    def get_run_alerts(self, run_id: str) -> list[Alert]:
        self.get_run(run_id)
        with self._db.read_connection() as conn:
            rows = conn.execute(
                """
                SELECT alert_id, alert_type, severity, affected_entity, metric_name,
                       observed_value_json, reference_value_json, threshold_json,
                       evidence_summary, sample_support, recommended_action
                FROM run_alerts WHERE run_id = ?
                """,
                [run_id],
            ).fetchall()

        alerts = [
            Alert(
                alert_id=r[0],
                alert_type=r[1],
                severity=r[2],
                affected_entity=r[3],
                metric_name=r[4],
                observed_value=json.loads(r[5]) if r[5] is not None else None,
                reference_value=json.loads(r[6]) if r[6] is not None else None,
                threshold=json.loads(r[7]) if r[7] is not None else None,
                evidence_summary=r[8],
                sample_support=r[9],
                recommended_action=r[10],
            )
            for r in rows
        ]
        alerts.sort(
            key=lambda a: (
                -ALERT_SEVERITY_RANK[a.severity],
                a.alert_type.value,
                a.affected_entity,
                a.alert_id,
            )
        )
        return alerts
