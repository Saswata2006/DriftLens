# DriftLens REST API (Day 5)

## Phase D authentication contract

All analytical, operational, documentation, and OpenAPI endpoints require a valid owner session. Only `GET /health`, `GET /ready`, and `POST /auth/login` are public. `POST /auth/login` accepts owner username/password and sets an opaque HttpOnly session cookie; `GET /auth/session` returns the CSRF token for an authenticated session; `POST /auth/logout` invalidates it. Unsafe requests require `X-CSRF-Token` and an allowed Origin when an Origin is present. Direct API clients must log in, retain the cookie, obtain the CSRF token, and send it on writes. Login and analysis submission have per-client limits. `GET /api/v1/ops/metrics` returns bounded operational counters and readiness; `POST /api/v1/ops/backups` creates a consistent backup in the configured backup directory. Neither endpoint is public. API credentials are never placed in `NEXT_PUBLIC_*` variables.

Login rotates a supplied prior session token; logout and process restart revoke sessions. The session endpoint sends `Cache-Control: no-store`. Invalid usernames and passwords use the same generic response. Malformed Argon2id hashes and unsafe cookie or CORS configuration fail closed at startup. OpenAPI access requires authentication and cannot be used as an authorization bypass.

Before route handling, the backend rejects Host headers outside the exact local allowlist with `400`. Defaults are `localhost`, `127.0.0.1`, and `[::1]`; Compose also permits the internal service name `backend`. Invalid, duplicated, or out-of-range Host headers are rejected. `DRIFTLENS_ALLOWED_HOSTS` cannot contain wildcards or arbitrary domains. See the [operations runbook](operations-phase-d.md).

The older endpoint table below predates authentication; its business response codes remain in addition to `401`, `403`, and `429` where applicable.

DriftLens exposes a single-process FastAPI REST API (`backend/app/main.py`) with OpenAPI documentation at `/docs`.

> **Security & Deployment Notice**: This branch adds single-owner authentication for local use. Multi-tenant isolation, public TLS termination, and security clearance remain out of scope. Do not expose this API publicly.

---

## 1. Endpoints

| Method | Path | Status Codes | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | `200` | Liveness check. |
| `GET` | `/ready` | `200`, `503` | Minimal readiness status after the database check. |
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
