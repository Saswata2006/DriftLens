# DriftLens — ML Observability & Model Drift Debugger

DriftLens is a modular, model-agnostic ML observability platform for tabular binary classification models.

## Problem Statement

Machine learning models in production silently degrade due to upstream data quality regressions, covariate shift, concept drift, and localized slice failures. DriftLens separates data validation, statistical drift detection, and model debugging into clean, auditable layers.

## Current Implementation Status

**Days 1–6 Complete (Analytical Engines, DuckDB Persistence, FastAPI Backend, Docker Config & Next.js Dashboard):**
- Model-agnostic `DataContract`, resource-aware CSV ingestion, and `DataQualityEngine`.
- Statistical Data Drift Engine (`backend/engines/drift/`), Model Performance & Calibration Engine (`backend/engines/monitoring/`), Slice Debugging (`backend/engines/slicing/`), Alerts & Recommendations (`backend/engines/alerts/`), and `UnifiedMonitor` (`backend/engines/orchestration.py`).
- DuckDB Persistence & Model Registry (`backend/storage/`) with idempotent migrations, atomic run/metric/alert writes, and record-ID sanitization.
- FastAPI REST API (`backend/app/main.py`) with streaming upload limits, concurrency gating, historical trend comparisons, and allowlisted demo scenario execution.
- Next.js 16 / React 19 / TypeScript / Tailwind CSS 4 Observability Dashboard (`frontend/`) with Model Registry, Synthetic Demo Lab, CSV Upload execution, 6 scientific analytical views (Plotly.js), Historical Comparability Trends, sanitized JSON report export, dark/light themes, and WCAG 2.2 AA accessibility QA.
- Docker & Docker Compose backend packaging (`Dockerfile`, `docker-compose.yml`; container runtime verification scheduled for Day 7).

## Scope & Non-Goals (Through Day 6)

- **In scope (Days 1–6):** Analytical engines, CLI runners, DuckDB persistence, FastAPI REST API, history service, Next.js frontend workspace, local-only Docker backend config, and documentation.
- **Not yet implemented (Day 7 / Future):** Full-stack Docker runtime verification, authentication, public hosting, and multi-tenant production hardening.

## Planned Architecture

See [docs/architecture.md](docs/architecture.md), [docs/data_contract.md](docs/data_contract.md), [docs/statistical_methods.md](docs/statistical_methods.md), [docs/model_monitoring.md](docs/model_monitoring.md), [docs/slice_debugging.md](docs/slice_debugging.md), [docs/alert_policies.md](docs/alert_policies.md), [docs/api.md](docs/api.md), [docs/database.md](docs/database.md), [docs/deployment.md](docs/deployment.md), and [docs/frontend.md](docs/frontend.md).

## Development Roadmap

- **Day 1 (Done):** Project foundation, data contract, CSV ingestion, data quality engine, reproducible synthetic demo data.
- **Day 2 (Done):** Statistical numerical & categorical data drift engine, Benjamini-Hochberg FDR correction, and CLI drift runner.
- **Day 3 (Done):** Model performance, calibration, output drift, silent failure detection, and monitoring CLI runner.
- **Day 4 (Done):** Slice-based debugging, evidence-based alerts, status precedence, recommendations, and unified monitoring CLI.
- **Day 5 (Done):** DuckDB persistence, model registry, FastAPI REST API, historical trends, and Docker packaging.
- **Day 6 (Done):** Next.js observability dashboard, scientific Plotly visualizations, historical comparability safeguards, accessibility QA, and dependency security remediation.
- **Day 7 (Upcoming):** Docker runtime verification, end-to-end polish, and portfolio release documentation.

## Local Installation

Requires **Python 3.12**.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

For a clean install using the checked-in Python 3.12 dependency pins:

```bash
python3.12 -m venv /tmp/driftlens-venv
/tmp/driftlens-venv/bin/python -m pip install -r requirements.lock
/tmp/driftlens-venv/bin/python -m pip install -e . --no-deps
/tmp/driftlens-venv/bin/python -m pip check
```

The editable install uses isolated build dependencies; `--no-deps` preserves the
locked runtime packages. Run dataset generation with the same environment's Python.

## CSV ingestion limits

`IngestionConfig` applies to both reference and current files. Defaults: 100 MiB
per file, 100,000 records, 100 columns, 128 KiB per field, 2 million cells, and
a 256 MiB conservative estimated DataFrame budget. Limits can be lowered or raised
through `IngestionConfig` passed to `load_csv` or `load_reference_and_current`.
Oversized inputs raise actionable ingestion errors before pandas materializes a
DataFrame. UTF-8 comma-separated CSV with quoted fields and embedded newlines is
supported. Duplicate headers, malformed records, and decoding errors are rejected.

The memory estimate is a planning safeguard, not a hard cap. Pandas still loads
complete DataFrames, and peak memory may exceed the estimate, especially with
object columns or when reference and current frames coexist.

## Generate Reproducible Demo Datasets

```bash
python scripts/generate_demo_data.py
```

This generates 15 synthetic CSVs (1 reference dataset and 14 current monitoring scenarios) under `data/reference/` and `data/current/`, along with `data/scenario_manifest.json`.

## Running Tests & Quality Checks

```bash
python -m pytest -q
python -m pytest --cov=backend --cov=ml --cov-report=term-missing
python -m ruff check .
python -m ruff format --check .
```

For reproducible CI commands, isolated full-stack browser verification, and the separate release security gate, see [CI/CD and release verification](docs/ci-cd.md). The current [image findings](docs/security/container-scans.md) remain release blockers.

## Frontend Workspace (Day 6)

Requires **Node.js >= 20.9.0** (`v22.23.5` and `npm 10.9.9` verified; Vitest 5 uses `^22.12.0`). See [docs/frontend.md](docs/frontend.md) for full dependency versions, audit results, accessibility scope, and Playwright commands.

```bash
# Terminal 1: Start local single-worker FastAPI + DuckDB backend
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1

# Terminal 2: Clean install, verify, and run Next.js frontend
cd frontend
npm ci
npm run typecheck && npm run lint && npm test && npm run build
npm run start
```

## Synthetic Dataset Disclaimer

Day 3 monitoring uses the supplied predicted class to compute confidence and
includes observations exactly at the configured high-confidence threshold.
Confirmed failure rates require labels; missing labels yield unavailable rates.
Exported failure row positions refer to input DataFrame positions, and report
fields identify any truncated record list. See [model monitoring](docs/model_monitoring.md)
for metric availability, calibration warnings, and partial-label limitations.

Day 2 statistical drift status describes input distributions, not overall
monitoring health. The CLI reports blocking data quality errors separately and
exits 2 for invalid input; exit 0 means analysis completed with valid input,
including when drift is detected. See [statistical methods](docs/statistical_methods.md)
for thresholds and limitations.

All demo datasets generated by `ml/drift_simulator.py` are **100% synthetic**. Predicted probabilities and class labels are produced by a frozen mathematical scoring rule for demonstration and testing purposes only—they do **not** represent a trained, calibrated, or validated production ML model.
