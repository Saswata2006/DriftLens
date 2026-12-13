# DriftLens REST API (Day 5)

DriftLens exposes a single-process FastAPI REST API (`backend/app/main.py`) with OpenAPI documentation at `/docs`.

> **Security & Deployment Notice**: Authentication and multi-tenant isolation are out of scope for V1. Do **not** expose this API publicly without adding authentication, TLS termination, and network access controls.

---

## 1. Endpoints

| Method | Path | Status Codes | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | `200` | Liveness check. |
| `GET` | `/ready` | `200`, `503` | Database ping & concurrency gate status. |
| `POST` | `/api/v1/models` | `201`, `409`, `422` | Register a monitoring model. |
| `GET` | `/api/v1/models` | `200` | Paginated model list (`limit`, `offset`, `sort_by`, `sort_order`). |
| `GET` | `/api/v1/models/{model_id}` | `200`, `404` | Model metadata and registered versions. |
| `POST` | `/api/v1/models/{model_id}/versions` | `201`, `404`, `409`, `422` | Register a model version and its `DataContract`. |
| `POST` | `/api/v1/runs` | `201`, `404`, `413`, `422`, `503` | Upload reference & current CSVs and run unified monitoring. |
| `GET` | `/api/v1/runs` | `200` | Paginated run summaries filtered by `model_id` / `version_id`. |
| `GET` | `/api/v1/runs/{run_id}` | `200`, `404` | Retrieve full persisted monitoring report. |
| `GET` | `/api/v1/runs/{run_id}/alerts` | `200`, `404` | Retrieve run alerts and severity counts. |
| `GET` | `/api/v1/runs/{run_id}/slices` | `200`, `404` | Retrieve run slice-analysis report. |
| `GET` | `/api/v1/models/{model_id}/history` | `200`, `404` | Plotting-ready historical metric series and comparability warnings. |
| `GET` | `/api/v1/demo/scenarios` | `200` | List the 14 allowlisted synthetic demo scenarios. |
| `POST` | `/api/v1/demo/runs` | `201`, `404`, `503` | Run an allowlisted synthetic scenario without manual upload. |

---

## 2. Upload Safeguards, Concurrency & Error Envelope

- **Body & File Limits**: `MaxRequestBodySizeMiddleware` enforces `DRIFTLENS_MAX_REQUEST_BODY_BYTES` even when `Content-Length` is absent. Streaming upload handlers enforce `DRIFTLENS_MAX_FILE_SIZE_BYTES` and `DRIFTLENS_MAX_COMBINED_UPLOAD_BYTES`.
- **Untrusted Filenames**: Only `.csv` extensions are accepted; temporary files use random names and are deleted in `finally` blocks on both success and failure. Raw uploaded CSVs are never permanently stored or logged.
- **Concurrency Policy**: `RunConcurrencyGate` limits concurrent analytical executions to `DRIFTLENS_MAX_CONCURRENT_RUNS` (default `1`), failing fast with `503` when busy.
- **Error Envelope**: All errors return `{"error": {"code": ..., "message": ..., "details": ...}}` without internal tracebacks or filesystem paths.
