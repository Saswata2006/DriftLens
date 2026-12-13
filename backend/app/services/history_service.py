"""Historical monitoring trend and comparability service backed by DuckDB."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from backend.app.schemas.api import HistoryPoint, ModelHistoryResponse
from backend.storage.database import DatabaseManager
from backend.storage.repositories.models import ModelRepository


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class HistoryService:
    """Provides plotting-ready historical metric series and comparability checks."""

    def __init__(self, db: DatabaseManager, model_repo: ModelRepository) -> None:
        self._db = db
        self._model_repo = model_repo

    def get_model_history(
        self,
        model_id: str,
        *,
        version_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
        sort_order: str = "asc",
    ) -> ModelHistoryResponse:
        """Return chronological monitoring history and cross-run comparability warnings."""
        self._model_repo.get_model(model_id)
        if version_id is not None:
            self._model_repo.get_version_by_id(version_id)

        direction = "DESC" if sort_order.lower() == "desc" else "ASC"
        clauses = ["rm.model_id = ?"]
        params: list[Any] = [model_id]
        if version_id is not None:
            clauses.append("rm.version_id = ?")
            params.append(version_id)
        where_sql = " AND ".join(clauses)

        with self._db.read_connection() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) FROM run_metrics rm WHERE {where_sql}",
                params,
            ).fetchone()
            total = int(total_row[0]) if total_row else 0

            rows = conn.execute(
                f"""
                SELECT
                    rm.run_id,
                    rm.model_id,
                    rm.version_id,
                    mv.version,
                    rm.created_at,
                    mr.execution_status,
                    rm.overall_status,
                    mr.reference_row_count,
                    mr.current_row_count,
                    mr.reference_fingerprint,
                    mr.current_fingerprint,
                    mr.data_contract_json,
                    mr.configs_json,
                    rm.evaluated_features,
                    rm.drifted_features,
                    rm.drift_share,
                    rm.reference_label_coverage_pct,
                    rm.current_label_coverage_pct,
                    rm.accuracy,
                    rm.f1_score,
                    rm.roc_auc,
                    rm.brier_score,
                    rm.log_loss,
                    rm.ece,
                    rm.mce,
                    rm.high_confidence_error_rate,
                    rm.high_confidence_incorrect_count,
                    rm.alert_info_count,
                    rm.alert_warning_count,
                    rm.alert_high_count,
                    rm.alert_critical_count,
                    rm.total_alerts
                FROM run_metrics rm
                JOIN monitoring_runs mr ON rm.run_id = mr.run_id
                LEFT JOIN model_versions mv ON rm.version_id = mv.version_id
                WHERE {where_sql}
                ORDER BY rm.created_at {direction}, rm.run_id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()

        points: list[HistoryPoint] = []
        version_ids: set[str] = set()
        ref_fingerprints: set[str] = set()
        contracts: set[str] = set()
        configs: set[str] = set()
        coverages: list[float] = []

        for r in rows:
            version_ids.add(r[2])
            ref_fingerprints.add(r[9])
            contracts.add(r[11])
            configs.add(r[12])
            if r[17] is not None:
                coverages.append(float(r[17]))

            points.append(
                HistoryPoint(
                    run_id=r[0],
                    model_id=r[1],
                    version_id=r[2],
                    version=r[3],
                    execution_timestamp=_to_utc(r[4]),
                    execution_status=r[5],
                    overall_status=r[6],
                    reference_row_count=r[7],
                    current_row_count=r[8],
                    reference_fingerprint=r[9],
                    current_fingerprint=r[10],
                    evaluated_features=r[13],
                    drifted_features=r[14],
                    drift_share=r[15],
                    reference_label_coverage_pct=r[16],
                    current_label_coverage_pct=r[17],
                    accuracy=r[18],
                    f1_score=r[19],
                    roc_auc=r[20],
                    brier_score=r[21],
                    log_loss=r[22],
                    ece=r[23],
                    mce=r[24],
                    high_confidence_error_rate=r[25],
                    high_confidence_incorrect_count=r[26],
                    alert_info_count=r[27],
                    alert_warning_count=r[28],
                    alert_high_count=r[29],
                    alert_critical_count=r[30],
                    total_alerts=r[31],
                )
            )

        warnings: list[str] = []
        if len(version_ids) > 1:
            warnings.append(
                f"History spans {len(version_ids)} different model versions; "
                "trends may reflect model changes."
            )
        if len(ref_fingerprints) > 1:
            warnings.append(
                f"History spans {len(ref_fingerprints)} different reference dataset fingerprints."
            )
        if len(contracts) > 1:
            warnings.append("History spans runs with different data contracts.")
        if len(configs) > 1:
            warnings.append("History spans runs with different monitoring or drift configurations.")
        if len(coverages) >= 2 and (max(coverages) - min(coverages)) >= 15.0:
            warnings.append(
                f"Current label coverage varies substantially across runs "
                f"({min(coverages):.1f}% to {max(coverages):.1f}%)."
            )

        return ModelHistoryResponse(
            model_id=model_id,
            version_id=version_id,
            total=total,
            limit=limit,
            offset=offset,
            comparability_warnings=warnings,
            points=points,
        )
