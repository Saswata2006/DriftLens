# DriftLens — engineering case study

## Problem and objective

Aggregate drift checks can leave model failures unexplained. DriftLens is a model-agnostic, batch-oriented diagnostic workspace for tabular binary classification. It accepts reference and current CSVs containing features and model outputs; labels enable performance and confirmed-error analysis. It does not train, serve, or retrain models. The goal was to connect statistical evidence, model reliability, localized failures, and historical comparisons in one inspectable report.

## System design

The [Next.js workspace](frontend.md) uses a typed API client and runtime validation to call a single-worker [FastAPI service](api.md). The service validates the [data contract](data_contract.md) and upload limits, coordinates drift, performance, slice, calibration and alert engines, and stores unified reports in a persistent [DuckDB database](database.md). Users can inspect six analytical dashboards, run synthetic scenarios, compare history and export sanitized JSON. The [architecture](architecture.md) and [deployment guide](deployment.md) describe the single-process and localhost-only boundaries.

## Scientific method

Numerical drift uses two-sample Kolmogorov–Smirnov tests alongside PSI, Jensen–Shannon distance and Wasserstein distance. Categorical comparisons use chi-square tests and distribution effects. Benjamini–Hochberg correction is applied within documented test families. With labels, the monitor computes classification and probability metrics, high-confidence errors, reliability bins, ECE/MCE, Brier score and log loss. Slice diagnostics use metric-specific support gates, complement comparisons, confusion matrices and Wilson intervals. Historical views partition incompatible baselines or configurations. Alerts combine observed values with heuristic severity rules. See the [statistical methods](statistical_methods.md), [model monitoring](model_monitoring.md), [slice analysis](slice_debugging.md) and [alert policy](alert_policies.md) notes for definitions and limits.

## Controlled synthetic experiments

**Silent degradation — `monitoring_performance_degradation`:** reference accuracy **71.96%** fell to **51.35%** (−20.61 percentage points), although **0 of 8** measured input features were flagged for drift. F1 moved from approximately **0.490552** to **0.416317**; ECE from **0.018040** to **0.298506**. The monitor found **50 errors among 147 eligible high-confidence predictions** (34.01%), issued **58 alerts**, and assigned **critical** status. Input stability cannot establish prediction reliability; this experiment does not prove concept drift. [Application view](readme/screenshots/overview.webp).

**Hidden slice failure — `slice_hidden_failure`:** overall accuracy moved from **71.96%** to **66.85%** (−5.11 points). For `loan_purpose = small_business`, support was **512 reference / 180 current** records and accuracy fell from **70.3125%** to approximately **12.22%** (−58.09 points). The current slice was approximately **54.63 points** below overall and **60.03 points** below its complement; it contributed **23.83%** of observed errors. Its confusion matrix was `[[15,62],[96,7]]`, with a **95% Wilson interval of approximately 8.21%–17.81%**. Overall status was **action_required**. Exploratory slice associations do not establish causation or fairness certification. [Application view](readme/screenshots/slice-debugger.webp).

These controlled examples show why DriftLens goes beyond a conventional input-drift detector: it connects distribution checks to labeled outcomes, confidence, calibration, slices, alerts and persisted history. They are not production validation.

## Implementation and verification

Python 3.12, pandas, NumPy, SciPy, scikit-learn, FastAPI and DuckDB power analysis and persistence. Next.js 16, React 19, TypeScript, TanStack Query, Zod and Plotly power the workspace. Locked Python and npm dependencies, non-root Docker images, an isolated Compose browser suite and strict Trivy CI gate support reproducibility. Local verification reported **281 Python**, **36 Vitest** and **5 Playwright** passes (**322 total**), **95.03% backend/ML coverage**, **88 responsive checks**, and no axe-core violations in the tested views. The [latest inspected main CI run](https://github.com/Saswata2006/DriftLens/actions/runs/49392841400) passed backend, frontend and container integration jobs; its image security job failed.

## Challenges, boundaries and next steps

- Stable measured input distributions can coexist with performance loss; labels and calibration evidence add diagnostic coverage.
- Aggregate metrics can mask a supported failing slice; support gates and uncertainty intervals keep the comparison interpretable.
- DuckDB writes require one backend worker. The local stack has no authentication, tenant isolation or public deployment controls.
- The [latest hosted security audit](security/hosted-main-audit.md) and [local findings register](security/container-scans.md) remain release blockers. The hosted AMD64 scan reported **48 backend** and **46 frontend high** findings, with no critical findings; the setuptools metadata discrepancy needs investigation.
- Future work includes authenticated deployment boundaries, broader real-data validation, threshold calibration, and supported storage scaling. None is implemented or claimed as complete.
- `pyproject.toml` declares MIT, but the repository has no standalone license file. The owner should decide and add the intended license text before inviting reuse; this case study does not grant a license.

