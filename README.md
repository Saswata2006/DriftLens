<p align="center"><img src="docs/readme/hero.svg" alt="DriftLens: ML Observability and Model Drift Debugger. Detect drift, investigate silent failures, and understand model reliability." width="1200"></p>

# DriftLens

> **Phase D working branch:** Single-owner login, protected API and dashboard routes, operational metrics, and DuckDB backup/recovery are under verification. The strict image vulnerability gate remains blocked. See the [local operations runbook](docs/operations-phase-d.md) before starting this branch; the older quick-start and quality figures below describe the earlier baseline.

**A batch-oriented diagnostic workspace for tabular binary classification.** DriftLens accepts reference and current CSV datasets with features and model outputs, plus ground-truth labels when available. It checks data quality, statistical input and output drift, classification performance, high-confidence errors, population slices, probability calibration, historical reliability, and evidence-based alerts.

It evaluates supplied predictions; it does not train, host, or automatically retrain models. The included loan-default experiments are entirely synthetic.

| At a glance | Locally verified evidence |
| --- | --- |
| Analytical scope | 15 synthetic datasets · 14 monitoring scenarios · 13 REST API operations · 6 scientific dashboards |
| Quality | 281 Python tests · 36 Vitest tests · 5 Playwright specs · 95.03% backend + ML coverage |
| Interface | 11 primary screens · 88 responsive checks · automated axe-core checks within tested views |
| Deployment | Full-stack Docker Compose verified locally on ARM64 · non-root containers · persistent DuckDB |
| Release | **Security gate blocked** by unresolved image findings; no approved public release |

## Explore the workspace

The images below are actual screens captured from local synthetic-data runs. Select an image to inspect the full-resolution view.

[![Overview dashboard showing a critical run with 51.35% current accuracy, zero of eight drifted inputs, and 58 alerts](docs/readme/screenshots/overview.webp)](docs/readme/screenshots/overview.webp)

*Overview · the silent-degradation benchmark remains critical despite stable measured input features.*

| Run a scenario | Inspect input drift |
| --- | --- |
| [![Synthetic Demo Lab with flagship scenario selection](docs/readme/screenshots/demo-lab.webp)](docs/readme/screenshots/demo-lab.webp) | [![Data Drift Explorer with per-feature scientific charts](docs/readme/screenshots/drift-explorer.webp)](docs/readme/screenshots/drift-explorer.webp) |
| **Synthetic Demo Lab** · reproducible scenario selection | **Data Drift Explorer** · feature-level tests and effect sizes |

| Measure reliability | Investigate confirmed failures |
| --- | --- |
| [![Model Performance view with classification and probabilistic charts](docs/readme/screenshots/model-performance.webp)](docs/readme/screenshots/model-performance.webp) | [![Silent Failure Inspector showing 50 errors among 147 high-confidence predictions](docs/readme/screenshots/silent-failures.webp)](docs/readme/screenshots/silent-failures.webp) |
| **Model Performance** · reference/current metrics and confusion matrix | **Silent Failure Inspector** · labeled, high-confidence errors |

| Find localized failures | Examine probability quality |
| --- | --- |
| [![Slice Debugger showing the small-business slice and its confusion matrix](docs/readme/screenshots/slice-debugger.webp)](docs/readme/screenshots/slice-debugger.webp) | [![Calibration Lab showing reliability analysis](docs/readme/screenshots/calibration-lab.webp)](docs/readme/screenshots/calibration-lab.webp) |
| **Slice Debugger** · support, gaps, Wilson intervals | **Calibration Lab** · ECE, MCE, Brier score, log loss |

| Prioritize evidence | Track comparable history |
| --- | --- |
| [![Alert Center with severity and evidence-based actions](docs/readme/screenshots/alert-center.webp)](docs/readme/screenshots/alert-center.webp) | [![Run History with Plotly trends and comparability safeguards](docs/readme/screenshots/monitoring-history.webp)](docs/readme/screenshots/monitoring-history.webp) |
| **Alert Center** · severity and recommended investigation | **Monitoring History** · persisted runs and disconnected incompatible series |

## Case study 01 · Silent model degradation

**Controlled synthetic scenario:** `monitoring_performance_degradation`. Input-feature drift flags alone would miss the observed reliability decline.

![Comparison of 71.96% reference and 51.35% current accuracy despite zero of eight features flagged for input drift](docs/readme/benchmark-silent-degradation.svg)

| Signal | Reference | Current |
| --- | ---: | ---: |
| Accuracy | 71.96% | **51.35%** (−20.61 percentage points) |
| F1 | ≈ 0.490552 | ≈ 0.416317 |
| Expected calibration error | ≈ 0.018040 | ≈ 0.298506 |
| Flagged input features | — | **0 of 8** |
| Confirmed high-confidence errors | — | **50 of 147** (≈ 34.01%) |

The overall analytical status is **critical**. [See the actual Model Performance screen.](docs/readme/screenshots/model-performance.webp) Stable measured input distributions do not establish reliable predictions. This experiment does not prove concept drift; label quality, outcome relationships, and pipeline changes all warrant investigation.

## Case study 02 · Hidden small-business slice failure

**Controlled synthetic scenario:** `slice_hidden_failure`. Aggregate accuracy declines modestly while one supported segment deteriorates sharply.

![Overall accuracy falls 5.11 points while small-business slice accuracy falls 58.09 points](docs/readme/benchmark-hidden-slice.svg)

| Signal | Reference | Current |
| --- | ---: | ---: |
| Overall accuracy | 71.96% | 66.85% (−5.11 pp) |
| `loan_purpose = small_business` records | 512 | 180 |
| Small-business accuracy | 70.3125% | **≈ 12.22%** (−58.09 pp) |
| Slice gap vs. current overall / complement | — | −54.63 pp / −60.03 pp |
| Slice contribution to observed errors | — | 23.83% |
| Slice confusion matrix `[[TN, FP], [FN, TP]]` | — | `[[15, 62], [96, 7]]` |
| 95% Wilson accuracy interval | — | ≈ 8.21%–17.81% |

The overall analytical status is **action_required**. [See the actual Slice Debugger screen.](docs/readme/screenshots/slice-debugger.webp) The slice result calls for investigation; exploratory associations do not establish causation or certify fairness. Overall deterioration and slice deterioration are different signals.

## How the analysis works

![DriftLens architecture: browser, Next.js, typed client, FastAPI, analytical engines, report, and DuckDB](docs/readme/architecture.svg)

One Next.js App Router frontend calls a typed API client with runtime validation. A single FastAPI process validates the data contract and CSV quality, then coordinates drift, monitoring, slice, calibration, and alert engines into a unified report. DuckDB stores runs for history and report retrieval; the UI supports sanitized JSON export. There are no queues, distributed writers, or model-serving components.

| Layer | Implemented methods |
| --- | --- |
| Data contract | Schema, label, probability, category and quality validation; bounded CSV ingestion |
| Input drift | Numerical two-sample Kolmogorov–Smirnov, PSI, Jensen–Shannon distance and Wasserstein distance; categorical chi-square and distribution effects; Benjamini–Hochberg correction across valid feature tests |
| Model-output drift | Predicted-class, positive-class probability and predicted-class confidence distributions; Benjamini–Hochberg correction across the three output tests |
| Model monitoring | Accuracy, balanced accuracy, precision, recall, specificity, F1, MCC, ROC-AUC, average precision, Brier score and log loss; confirmed high-confidence errors require labels |
| Calibration | Reliability bins, expected and maximum calibration error; sparse-bin warnings |
| Slices | Metric-specific support gates, reference/current and complement comparisons, confusion matrices, Wilson confidence intervals |
| History and alerts | Persisted runs, baseline/configuration comparability safeguards, observed values and heuristic severity thresholds |

The tests and thresholds are diagnostic tools, not universal production decision rules. Statistical significance alone is not practical effect size; performance comparisons are descriptive, and missing labels restrict what can be confirmed. A stable synthetic batch can still produce alert volume through sampling variation and multiple slice evaluations; see [alert policy sensitivity](docs/alert_policies.md#controlled-stable-batch-diagnostic). Full definitions and limitations are in the [statistical](docs/statistical_methods.md), [model monitoring](docs/model_monitoring.md), and [slice debugging](docs/slice_debugging.md) notes.

## Engineering evidence

![Locally verified: 281 Python tests, 36 Vitest tests, five browser specs, 95.03% coverage, and 88 responsive checks](docs/readme/engineering-quality.svg)

All **322 reported passing tests** were verified locally: 281 Python, 36 Vitest and five Playwright specifications. Backend and ML coverage measured **95.03%**. The browser suite exercised the real containerized stack, two flagship benchmarks, 88 responsive checks and automated axe-core checks with zero detected violations in the tested scope. This is not formal WCAG certification. Python and npm installs use checked-in locks; CI checks runtime-lock synchronization, Docker health, and isolated browser runs. DuckDB persistence was verified across backend restart and container recreation.

**GitHub-hosted status:** the [latest inspected main run](https://github.com/Saswata2006/DriftLens/actions/runs/49392841400) on 14 December 2026 completed with **failure**. Backend, frontend, and container browser integration jobs passed. The strict image security job failed on unresolved findings. No passing security badge is shown.

## Stack

| Area | Technology |
| --- | --- |
| ML and statistics | Python 3.12, pandas, NumPy, SciPy, scikit-learn |
| API and persistence | FastAPI, Pydantic, Uvicorn, DuckDB |
| Frontend and visualization | Next.js 16.5.1, React 19, TypeScript, Tailwind CSS, TanStack Query, Zod, Plotly |
| Verification | pytest, Ruff, Vitest, Playwright, axe-core, coverage, npm audit |
| Local deployment and security | Docker Compose, non-root images, GitHub Actions, Trivy |

## Run locally

The full-stack Docker changes are merged into the default branch. Docker Desktop and Compose are required.

```bash
git clone https://github.com/Saswata2006/DriftLens.git
cd DriftLens
docker compose up --build -d
docker compose ps
```

Wait for **both services to be healthy** and confirm the workspace connects to the API. Frontend: <http://127.0.0.1:3000>. API: <http://127.0.0.1:8000>. API docs: <http://127.0.0.1:8000/docs>.

Open **New Monitoring Run → Synthetic Demo Lab** and execute `monitoring_performance_degradation` or `slice_hidden_failure`. The [demo API](docs/api.md) also accepts either scenario name at `POST /api/v1/demo/runs`. Run reports persist in the named DuckDB volume.

```bash
docker compose down
```

`down` retains the named volume. Deleting that volume deletes persisted monitoring history; do not use `down -v` when keeping data. Port, CORS, backup, and restart guidance is in the [deployment guide](docs/deployment.md).

For manual development, create a Python 3.12 virtual environment, install `requirements.lock`, then install the project with `--no-deps`. Generate synthetic datasets with `python scripts/generate_demo_data.py`; run Uvicorn with **one worker**. In `frontend/`, run `npm ci` and `npm run dev`. Start from [.env.example](.env.example) and [frontend/.env.example](frontend/.env.example) for local settings. See [frontend development](docs/frontend.md) and [CI reproduction](docs/ci-cd.md) for exact commands.

## Security and operating limits

The last local **Trivy 0.77.0 ARM64 image scan**, recorded 15 December 2026, found:

| Image | Critical | High | Medium | Low | Unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Backend | 0 | **44** | 61 | 68 | 14 |
| Frontend | 0 | **42** | 59 | 65 | 14 |

Most reported high OS findings had no listed fix at scan time. The backend setuptools finding traces to pip's vendor SBOM without a runtime setuptools distribution; it remains visible pending owner review. Removing the optional `mount` package eliminated four high finding occurrences per image, while all 12 unique high advisory IDs remain. The [scan reports](docs/security/container-scans.md) and [advisory assessment](docs/security/high-advisory-assessment.md) contain the evidence. The strict release security gate remains **blocked**. Zero findings in the last npm audits do not clear container images.

This is a **local single-user** deployment. Authentication and multi-tenant isolation are absent; ports bind to localhost. DuckDB writes require one backend process. Labels are needed to confirm performance and failures. Synthetic experiments are not production validation, alert severities are investigation prompts, and report exports may retain sensitive aggregate or slice information. Do not expose this stack publicly without a separate security and deployment review.

## Repository guide

| Path | Purpose |
| --- | --- |
| `backend/app/`, `backend/engines/`, `backend/storage/` | API, analytical engines, DuckDB persistence |
| `frontend/` | Next.js workspace and browser tests |
| `ml/`, `data/` | Synthetic scenario generator and local generated data |
| `scripts/`, `tests/` | CLI tools, lock checks, isolated browser verification, Python tests |
| `docs/`, `.github/workflows/` | Methods, deployment, security evidence, CI configuration |

Read the [architecture](docs/architecture.md), [API reference](docs/api.md), [database guide](docs/database.md), [data contract](docs/data_contract.md), [frontend guide](docs/frontend.md), [deployment guide](docs/deployment.md), [CI/CD guide](docs/ci-cd.md), and [security findings](docs/security/container-scans.md).

---

**Saswataduity Bhuin** · Computer Science Engineering student with a minor in Finance · [GitHub](https://github.com/Saswata2006)

DriftLens is an engineering study in making batch model behavior inspectable, with its analytical limits and release blockers kept visible.

![DriftLens signal motif](docs/readme/footer.svg)
