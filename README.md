# DriftLens — ML Observability & Model Drift Debugger

DriftLens is a modular, model-agnostic ML observability platform for tabular binary classification models.

## Problem Statement

Machine learning models in production silently degrade due to upstream data quality regressions, covariate shift, concept drift, and localized slice failures. DriftLens separates data validation, statistical drift detection, and model debugging into clean, auditable layers.

## Current Implementation Status

**Days 1–4 Complete (Foundation, Data Quality, Statistical Drift, Model Monitoring, Slicing, Alerts & Unified Orchestration):**
- Model-agnostic `DataContract` supporting `features_only`, `features_and_predictions`, and `full` monitoring modes.
- Safe CSV ingestion (`backend/app/services/ingestion.py`) with file/row/resource limits, duplicate-header detection, and structured exceptions.
- `DataQualityEngine` (`backend/engines/data_quality.py`) producing JSON-serializable `DataQualityReport`s separating blocking errors from non-blocking warnings.
- Statistical Data Drift Engine (`backend/engines/drift/`) with KS, PSI, Wasserstein, JS distance, assumption-checked Chi-square, Benjamini-Hochberg FDR correction, and CLI runner (`scripts/run_drift_analysis.py`).
- Model Performance, Calibration & Silent Failure Engine (`backend/engines/monitoring/`) with prediction/probability/confidence drift, confusion matrices, 11 classification/ranking metrics, equal-width calibration (ECE, MCE), high-confidence failure detection, performance comparison, and CLI runner (`scripts/run_model_monitoring.py`).
- Slice Debugging, Alerting & Unified Orchestration (`backend/engines/slicing/`, `backend/engines/alerts/`, `backend/engines/orchestration.py`) with automatic/user slice discovery, Wilson intervals, deterministic ranking, evidence-based alerts, status precedence, recommendations, and CLI runners (`scripts/run_slice_analysis.py`, `scripts/run_full_monitoring.py`).
- Deterministic synthetic loan-default demo generator (`ml/drift_simulator.py`, `scripts/generate_demo_data.py`) producing 15 reproducible scenarios (6 Day 1 + 5 Day 3 + 4 Day 4) and `data/scenario_manifest.json`.

## Scope & Non-Goals (Through Day 4)

- **In scope (Days 1–4):** Project scaffolding, Python 3.12 packaging, data contract, CSV ingestion, data quality engine, statistical feature drift engine, model performance/calibration/silent-failure monitoring, slice debugging, alerts, recommendations, unified orchestration, CLI runners, synthetic demo datasets, unit/integration tests, and documentation.
- **Not yet implemented (Future Days):** DuckDB/historical storage, FastAPI endpoints, Docker infrastructure, and Next.js frontend.

## Planned Architecture

See [docs/architecture.md](docs/architecture.md), [docs/data_contract.md](docs/data_contract.md), [docs/statistical_methods.md](docs/statistical_methods.md), [docs/model_monitoring.md](docs/model_monitoring.md), [docs/slice_debugging.md](docs/slice_debugging.md), and [docs/alert_policies.md](docs/alert_policies.md).

## Development Roadmap

- **Day 1 (Done):** Project foundation, data contract, CSV ingestion, data quality engine, reproducible synthetic demo data.
- **Day 2 (Done):** Statistical numerical & categorical data drift engine, Benjamini-Hochberg FDR correction, and CLI drift runner.
- **Day 3 (Done):** Model performance, calibration, output drift, silent failure detection, and monitoring CLI runner.
- **Day 4 (Done):** Slice-based debugging, evidence-based alerts, status precedence, recommendations, and unified monitoring CLI.
- **Upcoming:** Historical run persistence (DuckDB), FastAPI backend, and Next.js frontend.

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

This generates 6 synthetic CSVs under `data/reference/` and `data/current/`, along with `data/scenario_manifest.json`.

## Running Tests & Quality Checks

```bash
python -m pytest -q
python -m pytest --cov=backend --cov=ml --cov-report=term-missing
python -m ruff check .
python -m ruff format --check .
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
