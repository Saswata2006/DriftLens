# DriftLens DuckDB Persistence & Registry (Day 5)

DriftLens uses **DuckDB** (`backend/storage/`) for local, embedded, transactional persistence.

---

## 1. Schema Tables (`backend/storage/migrations.py`)

1. `schema_migrations`: Tracks applied migration versions idempotently.
2. `models`: `model_id` (PK), `name`, `description`, `task_type` (`binary_classification`), `created_at` (UTC), `metadata_json`.
3. `model_versions`: `version_id` (PK), `model_id` (FK), `version`, `data_contract_json`, `created_at` (UTC), `metadata_json`, `UNIQUE (model_id, version)`.
4. `monitoring_runs`: `run_id` (PK), `model_id` (FK), `version_id` (FK), `created_at` (UTC), `execution_status`, `overall_status`, `reference_row_count`, `current_row_count`, `reference_fingerprint` (SHA-256), `current_fingerprint` (SHA-256), `data_contract_json`, `configs_json`, `schema_version`, `report_json` (authoritative sanitized JSON), `duration_ms`, `error_message`.
5. `run_metrics`: Derived summary metrics and alert severity counts for fast historical queries, written atomically in the same transaction as `monitoring_runs`.
6. `run_alerts`: Normalized per-run alert rows written atomically with `monitoring_runs`.

---

## 2. Privacy, Consistency & Single-Process Constraint

- **Record ID Sanitization**: `sanitize_report_for_persistence` strips `record_id` values from persisted silent-failure diagnostic records by default (`include_record_ids=False`). Note that removing `record_id` values does **not** guarantee complete anonymization of analytical reports (aggregate metrics, slice counts, or rare category names may still be present).
- **Execution vs. Health Status**: `execution_status = "completed"` even when `overall_status` is `critical` or `action_required`.
- **Historical Comparability**: `HistoryService` distinguishes `execution_timestamp` from source data timestamps and emits warnings when comparing runs across different model versions, reference fingerprints, data contracts, configurations, or label coverages.
- **Single-Process Constraint**: DuckDB locks the database file for writes; deploy with **1 worker** (`--workers 1`) and serialized transactions via `DatabaseManager`.
