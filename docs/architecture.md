# DriftLens Architecture

## Phase D operational path

The local-first deployment uses one FastAPI worker and DuckDB writer. An Argon2 owner hash is supplied outside Git. FastAPI stores opaque, expiring sessions in process memory and sends a HttpOnly cookie; unsafe requests require a CSRF token and allowed browser origin. Next.js proxy checks the backend session before serving dashboard routes. The health and readiness endpoints expose only status; operational metrics and backup creation require the owner session. Uploaded CSVs are bounded and removed after analysis; reports remain sanitized. DuckDB exports occur under the connection lock, and restoration imports into a new isolated database path. See [operations](operations-phase-d.md) for lifecycle and retention details.

This document traces the implemented architecture of **DriftLens — ML Observability & Model Drift Debugger**. The milestone labels below describe its development sequence; the API, DuckDB persistence, and Next.js frontend are implemented on the unmerged `feat/production-hardening` branch.

## 1. Separation of Concerns

DriftLens is structured into five decoupled layers:

1. **Data Ingestion & Contracts (`backend/app/schemas/`, `backend/app/services/ingestion.py`, `backend/app/core/`)**
   - *Implemented in Day 1.*
   - Enforces the model-agnostic `DataContract`, validates CSV files safely (size/row limits, duplicate headers, malformed rows, empty files), and raises structured exceptions without mutating source files.
   - A CSV preflight checks file size, record count, column count, field length,
     cell count, and estimated DataFrame memory before pandas parsing. Complete
     DataFrames are still materialized; this is not streaming ingestion or a
     hard peak-memory guarantee.
2. **Statistical & Quality Engines (`backend/engines/`)**
   - *Day 1:* `data_quality.py` implements schema compatibility, type/bounds checks, missingness, duplicate IDs, label validation, and JSON-serializable `DataQualityReport` generation.
   - *Day 2:* `backend/engines/drift/` implements numerical drift (`ks_2samp`, PSI, Wasserstein, JS distance), categorical drift (PSI, JS distance, assumption-checked Chi-square), Benjamini-Hochberg FDR correction, and `DriftDetector` producing strict JSON-serializable `DatasetDriftReport`s.
   - *Day 3:* `backend/engines/monitoring/` implements model-output drift (prediction, probability, confidence), binary classification performance & confusion matrix, probability calibration (ECE/MCE/reliability bins), silent failure detection, and reference-vs-current performance comparison via `ModelMonitor`.
   - *Day 4:* `backend/engines/slicing/`, `backend/engines/alerts/`, and `backend/engines/orchestration.py` implement slice discovery/evaluation/ranking, evidence-based alerts, overall status precedence, corrective recommendations, and `UnifiedMonitor`.
   - DuckDB persistence, FastAPI, Docker, and Next.js are implemented in the layers below.
3. **Persistence & Storage (`backend/storage/`)**
   - *Implemented in Day 5.*
   - DuckDB-backed single-process persistence (`DatabaseManager`, idempotent `migrations.py`, `ModelRepository`, `RunRepository`) storing models, versioned data contracts, atomic monitoring runs, derived metrics, and alerts.
4. **API Layer (`backend/app/`)**
   - *Implemented in Day 5.*
   - FastAPI REST API (`main.py`, `api/routes/`, `services/`) with streaming upload limits, guaranteed temp-file cleanup, concurrency gating, historical trend endpoints, and allowlisted demo runs.
5. **Visualization & Frontend (Next.js)**
   - *Implemented.* Next.js App Router serves the protected dashboard, login, Plotly views, monitoring workflows, and sanitized report export. A server-side proxy checks the owner session before protected navigation.

## 2. Day 1 Data Flow

```text
CSV Files (reference / current)
        │
        ▼
[ingestion.py] ──(validates file, headers, limits, required cols)──▶ DataFrame
        │
        ▼
[DataQualityEngine] ──(evaluates against DataContract & reference)──▶ DataQualityReport (JSON)
```

## 3. Synthetic Simulation Layer (`ml/`)

Day 3 model monitoring in `backend/engines/monitoring/` evaluates output drift,
classification, calibration, and confirmed failures after shared data-quality
validation. It does not infer correctness from unlabeled predictions. The CLI
returns status 2 for blocking quality errors and leaves downstream metrics
unavailable in that case.

- `ml/drift_simulator.py` and `scripts/generate_demo_data.py` provide deterministic, reproducible synthetic loan-default datasets for testing and demonstration.
- This layer is strictly isolated from `backend/` monitoring logic so that the observability engine remains completely model-agnostic.
