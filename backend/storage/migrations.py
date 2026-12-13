"""Idempotent versioned schema migrations for DuckDB."""

from __future__ import annotations

from datetime import UTC, datetime

from backend.storage.database import DatabaseManager

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        "initial_schema",
        [
            """
            CREATE TABLE IF NOT EXISTS models (
                model_id VARCHAR PRIMARY KEY,
                name VARCHAR NOT NULL,
                description VARCHAR,
                task_type VARCHAR NOT NULL,
                created_at TIMESTAMPTZ NOT NULL,
                metadata_json VARCHAR NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS model_versions (
                version_id VARCHAR PRIMARY KEY,
                model_id VARCHAR NOT NULL REFERENCES models(model_id),
                version VARCHAR NOT NULL,
                data_contract_json VARCHAR NOT NULL,
                created_at TIMESTAMPTZ NOT NULL,
                metadata_json VARCHAR NOT NULL,
                UNIQUE (model_id, version)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS monitoring_runs (
                run_id VARCHAR PRIMARY KEY,
                model_id VARCHAR NOT NULL REFERENCES models(model_id),
                version_id VARCHAR NOT NULL REFERENCES model_versions(version_id),
                created_at TIMESTAMPTZ NOT NULL,
                execution_status VARCHAR NOT NULL,
                overall_status VARCHAR NOT NULL,
                reference_row_count INTEGER NOT NULL,
                current_row_count INTEGER NOT NULL,
                reference_fingerprint VARCHAR NOT NULL,
                current_fingerprint VARCHAR NOT NULL,
                data_contract_json VARCHAR NOT NULL,
                configs_json VARCHAR NOT NULL,
                schema_version VARCHAR NOT NULL,
                report_json VARCHAR NOT NULL,
                duration_ms DOUBLE NOT NULL,
                error_message VARCHAR
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS run_metrics (
                run_id VARCHAR PRIMARY KEY REFERENCES monitoring_runs(run_id),
                model_id VARCHAR NOT NULL,
                version_id VARCHAR NOT NULL,
                created_at TIMESTAMPTZ NOT NULL,
                overall_status VARCHAR NOT NULL,
                evaluated_features INTEGER,
                drifted_features INTEGER,
                drift_share DOUBLE,
                reference_label_coverage_pct DOUBLE,
                current_label_coverage_pct DOUBLE,
                accuracy DOUBLE,
                f1_score DOUBLE,
                roc_auc DOUBLE,
                brier_score DOUBLE,
                log_loss DOUBLE,
                ece DOUBLE,
                mce DOUBLE,
                high_confidence_error_rate DOUBLE,
                high_confidence_incorrect_count INTEGER,
                alert_info_count INTEGER NOT NULL,
                alert_warning_count INTEGER NOT NULL,
                alert_high_count INTEGER NOT NULL,
                alert_critical_count INTEGER NOT NULL,
                total_alerts INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS run_alerts (
                id VARCHAR PRIMARY KEY,
                run_id VARCHAR NOT NULL REFERENCES monitoring_runs(run_id),
                alert_id VARCHAR NOT NULL,
                alert_type VARCHAR NOT NULL,
                severity VARCHAR NOT NULL,
                affected_entity VARCHAR NOT NULL,
                metric_name VARCHAR NOT NULL,
                observed_value_json VARCHAR,
                reference_value_json VARCHAR,
                threshold_json VARCHAR,
                evidence_summary VARCHAR NOT NULL,
                sample_support INTEGER,
                recommended_action VARCHAR NOT NULL
            )
            """,
        ],
    ),
]


def apply_migrations(db: DatabaseManager) -> list[int]:
    """Apply all pending DuckDB schema migrations idempotently."""
    applied_versions: list[int] = []
    with db.transaction() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name VARCHAR NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL
            )
            """
        )
        rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
        existing = {int(r[0]) for r in rows}

        for version, name, statements in MIGRATIONS:
            if version in existing:
                continue
            for stmt in statements:
                conn.execute(stmt)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                [version, name, datetime.now(tz=UTC)],
            )
            applied_versions.append(version)

    return applied_versions
