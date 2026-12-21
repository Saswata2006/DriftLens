<p align="center"><img src="docs/readme/hero.svg" alt="DriftLens: ML Observability and Model Drift Debugger. Detect drift, investigate silent failures, and understand model reliability." width="1200"></p>

# DriftLens

> **Project closeout:** This page describes the unmerged `feat/production-hardening` branch at `c3ba290`. The default `main` branch is an earlier implementation. The latest hosted functional jobs passed; the strict image vulnerability gate failed. This is a local research prototype, not an approved public release. See the [local operations runbook](docs/operations-phase-d.md).

**A batch-oriented diagnostic workspace for tabular binary classification.** DriftLens accepts reference and current CSV datasets with features and model outputs, plus ground-truth labels when available. It checks data quality, statistical input and output drift, classification performance, high-confidence errors, population slices, probability calibration, historical reliability, and evidence-based alerts.

It evaluates supplied predictions; it does not train, host, or automatically retrain models. The included loan-default experiments are entirely synthetic.

| At a glance | Verified branch evidence |
| --- | --- |
| Analytical scope | 15 synthetic datasets · 14 monitoring scenarios · 6 scientific dashboards |
| Quality | 328 Python tests · 36 Vitest tests · 7 browser tests across 6 specifications · 95.69% backend + ML coverage |
| Interface | 11 primary screens · 88 responsive checks · automated axe-core checks within tested views |
| Deployment | Isolated full-stack Compose verified on hosted AMD64 · non-root, read-only containers · persistent DuckDB |
| Release | **Security gate blocked** by unresolved image findings; no approved public release |

## Explore the workspace

The images below are actual screens captured from local synthetic-data runs. Select an image to inspect the full-resolution view.

[![Historical overview capture showing critical status and 51.35% current accuracy](docs/readme/screenshots/overview.webp)](docs/readme/screenshots/overview.webp)

*Historical overview capture · the current evidence_v2 benchmark remains critical with 43 alerts despite 0/8 flagged input features. The capture predates the frozen alert policy.*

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

The frozen evidence_v2 report has **43 alerts** and **critical** overall status. [See the actual Model Performance screen.](docs/readme/screenshots/model-performance.webp) Stable measured input distributions do not establish reliable predictions. This experiment does not prove concept drift; label quality, outcome relationships, and pipeline changes all warrant investigation.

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

One Next.js App Router frontend calls a typed API client with runtime validation. A single FastAPI process validates the data contract and CSV quality, then coordinates drift, monitoring, slice, calibration, and alert engines into a unified report. DuckDB stores runs for history and report retrieval; the UI supports sanitized JSON export. Single-owner Argon2 authentication protects the dashboard and analytical API. Opaque, expiring server-side sessions, HttpOnly cookies, CSRF checks, strict local Host and Origin allowlists, and login rate limiting protect the local workflow. There are no queues, distributed writers, or model-serving components.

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

The frozen [evidence_v2 held-out evaluation](docs/alert_policies.md) reduced stable actionable alerts from **34/100** to **3/100** synthetic runs, while mild-degradation detection fell from **8/10** to **6/10**. Mean raw stable alerts were **7.07**. The policy preserves legacy report compatibility; these controlled results are not production false-alert rates or universal detection guarantees.

## Engineering evidence

![Historical engineering baseline artwork](docs/readme/engineering-quality.svg)

*The artwork records an earlier baseline; current hosted results follow.* The [PR #7 run at `c3ba290`](https://github.com/Saswata2006/DriftLens/actions/runs/50808295645) passed **328 Python tests** at **95.69%** backend/ML coverage, **36 Vitest tests**, and **7 Playwright tests across six specifications**. The browser integration job exercised both flagship benchmarks, **88 responsive checks**, and axe-core assertions with no detected violations in tested views. This is not formal WCAG certification. The backend job also passed Ruff, pip check, and runtime-lock synchronization; the frontend job passed typecheck, ESLint, production build, and both npm audits. Isolated Compose integration checked DuckDB persistence and recovery. Previous local results describe the earlier working tree, while these numbers are hosted evidence for the committed branch.

**GitHub-hosted status:** all three functional jobs passed in [run 50808295645](https://github.com/Saswata2006/DriftLens/actions/runs/50808295645) on the unmerged branch. The fourth, strict image security job failed. The default `main` branch has an earlier implementation and separate evidence.

## Stack

| Area | Technology |
| --- | --- |
| ML and statistics | Python 3.12, pandas, NumPy, SciPy, scikit-learn |
| API and persistence | FastAPI, Pydantic, Uvicorn, DuckDB |
| Frontend and visualization | Next.js 16.5.1, React 19, TypeScript, Tailwind CSS, TanStack Query, Zod, Plotly |
| Verification | pytest, Ruff, Vitest, Playwright, axe-core, coverage, npm audit |
| Local deployment and security | Docker Compose, non-root images, GitHub Actions, Trivy |

## Run locally

This authenticated workflow is on `feat/production-hardening`, which is not merged into `main`. Docker Desktop, Compose, and Python 3.12 are required. Initialize the owner before starting; the backend fails closed without a valid Argon2 hash.

```bash
git clone https://github.com/Saswata2006/DriftLens.git
cd DriftLens
git switch feat/production-hardening
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
read -s DRIFTLENS_PASSWORD_INPUT
export DRIFTLENS_OWNER_USERNAME="your-owner-name"
export DRIFTLENS_OWNER_PASSWORD_HASH="$(DRIFTLENS_PASSWORD_INPUT="$DRIFTLENS_PASSWORD_INPUT" .venv/bin/python -c 'import os; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(os.environ["DRIFTLENS_PASSWORD_INPUT"]))')"
unset DRIFTLENS_PASSWORD_INPUT
export DRIFTLENS_COOKIE_SECURE=false
docker compose up --build -d
docker compose ps
```

Wait for **both services to be healthy**, then log in at <http://127.0.0.1:3000/login>. The API is at <http://127.0.0.1:8000>; its documentation requires the owner session. The `DRIFTLENS_COOKIE_SECURE=false` setting is for this loopback HTTP demo only. Keep the owner hash out of Git and shared environment files.

Open **New Monitoring Run → Synthetic Demo Lab** and execute `monitoring_performance_degradation` or `slice_hidden_failure`. The [demo API](docs/api.md) also accepts either scenario name at `POST /api/v1/demo/runs`. Run reports persist in the named DuckDB volume.

```bash
docker compose down
```

`down` retains the named volume. Deleting that volume deletes persisted monitoring history; do not use `down -v` when keeping data. Port, CORS, backup, and restart guidance is in the [deployment guide](docs/deployment.md).

For manual development, install the project with `--no-deps` in the Python 3.12 environment above. Generate synthetic datasets with `python scripts/generate_demo_data.py`; run Uvicorn with **one worker**. In `frontend/`, run `npm ci` and `npm run dev`. Start from [.env.example](.env.example) and [frontend/.env.example](frontend/.env.example) for local settings. See the [operations runbook](docs/operations-phase-d.md), [frontend development](docs/frontend.md), and [CI reproduction](docs/ci-cd.md) for exact commands, backup and recovery, limits, and troubleshooting.

## Security and operating limits

The latest hosted [PR #7 exact-image scan](docs/security/phase-e1-1-rollback.md) used **Trivy 0.70.0** on **Linux amd64 Debian 13.8** images. Its vulnerability database was updated `2026-12-21T11:02:03.660774006Z`:

| Image | Critical | High | Medium | Low | Unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Backend | 0 | **47** | 71 | 67 | 20 |
| Frontend | 0 | **46** | 70 | 65 | 20 |

The hosted reports contain **15 distinct high advisory IDs per image** and list **no fixed version** for any high finding. See the [exact image IDs, artifact, and vendor assessment](docs/security/phase-e1-1-rollback.md). Historical local ARM64 counts are in the [scan reports](docs/security/container-scans.md); they are not interchangeable with the hosted amd64 scan. The strict release security gate remains **blocked**. Zero findings in the hosted npm audits do not clear container images.

This is a **local single-owner** deployment with authentication, strict Host validation against DNS rebinding, session and CSRF protection, localhost-only bindings, non-root read-only containers, dropped capabilities, no-new-privileges, and resource limits. DuckDB writes require one backend process. Owner sessions and rate counters are process-local; backups and persisted reports require private storage. The authenticated metrics endpoint exposes process-local operational counters without prediction-record labels. Request logging omits dataset paths, CSV contents, credentials, tokens, and record IDs. Labels are needed to confirm performance and failures; delayed labels limit what can be concluded. Synthetic experiments are not production validation, alert severities are investigation prompts, and sanitized report exports may retain sensitive aggregates or slice information. Do not expose this stack publicly without a separate security and deployment review.

## Repository guide

| Path | Purpose |
| --- | --- |
| `backend/app/`, `backend/engines/`, `backend/storage/` | API, analytical engines, DuckDB persistence |
| `frontend/` | Next.js workspace and browser tests |
| `ml/`, `data/` | Synthetic scenario generator and local generated data |
| `scripts/`, `tests/` | CLI tools, lock checks, isolated browser verification, Python tests |
| `docs/`, `.github/workflows/` | Methods, deployment, security evidence, CI configuration |

Read the [architecture](docs/architecture.md), [API reference](docs/api.md), [database guide](docs/database.md), [data contract](docs/data_contract.md), [frontend guide](docs/frontend.md), [deployment guide](docs/deployment.md), [CI/CD guide](docs/ci-cd.md), and [security findings](docs/security/container-scans.md).

`pyproject.toml` declares MIT, but the repository has no standalone `LICENSE` file. The project owner should resolve that discrepancy before inviting reuse; this documentation does not add licensing terms.

---

**Saswataduity Bhuin** · Computer Science Engineering student with a minor in Finance · [GitHub](https://github.com/Saswata2006)

DriftLens is an engineering study in making batch model behavior inspectable, with its analytical limits and release blockers kept visible.

![DriftLens signal motif](docs/readme/footer.svg)
