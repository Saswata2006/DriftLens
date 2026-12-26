# DriftLens portfolio handoff

## Portfolio copy

**Title:** DriftLens — ML Observability and Model Drift Debugger  
**Subtitle:** Explain batch-model reliability beyond input drift.

**Description:** DriftLens is a local, model-agnostic diagnostic workspace for tabular binary classification. It compares reference and current CSV batches, validates data quality, and connects statistical drift to labeled performance, high-confidence errors, slice behavior, probability calibration, evidence-based alerts, and historical reports. The loan-default demonstrations are entirely synthetic. DriftLens evaluates supplied predictions; it does not train, serve, or retrain a model.

**Technology stack:** Python 3.12, pandas, NumPy, SciPy, scikit-learn, FastAPI, Pydantic, DuckDB; Node 22, Next.js 16, React 19, TypeScript, TanStack Query, Zod, Plotly; Docker Compose, pytest, Vitest, Playwright, axe-core, GitHub Actions, and Trivy. Python and npm dependencies are locked.

**Architecture:** A Next.js dashboard uses a typed, runtime-validated API client. One FastAPI worker validates contracts and bounded CSV uploads, then coordinates drift, performance, slice, calibration, and alert engines into a unified report. DuckDB stores model metadata and reports for retrieval, history, and sanitized JSON export. A local single-owner Argon2 login uses server-side sessions, HttpOnly cookies, CSRF checks, exact local Host/Origin allowlists, and rate limits. Compose binds to loopback and uses non-root, read-only containers. The single DuckDB writer is an explicit scaling boundary.

**Branch:** [feat/production-hardening](https://github.com/Saswata2006/DriftLens/tree/feat/production-hardening) · [PR #7](https://github.com/Saswata2006/DriftLens/pull/7), unmerged.

## Three quantified achievements

1. **Exposed silent degradation:** In a frozen synthetic benchmark, **0/8** input features were flagged for drift while accuracy fell **71.96% → 51.35%** (−20.61 percentage points); **50/147** labeled high-confidence predictions were wrong. The `evidence_v2` report was **critical** with 43 alerts.
2. **Localized a hidden segment failure:** A supported small-business slice fell from **70.3125% → about 12.22%** accuracy on **512 → 180** records, while overall current accuracy was **66.85%**. The slice contributed **23.83%** of observed errors; the report status was **action_required**.
3. **Measured an alert tradeoff and verified the stack:** A held-out synthetic evaluation reduced stable actionable alerts from **34/100 to 3/100** batches, while mild-degradation detection moved from **8/10 to 6/10**. Hosted PR #7 checks at `c429c38` passed backend, frontend, and container browser integration; the strict image security gate failed. The last documented functional run counted **328 Python tests at 95.69% coverage**, **36 Vitest tests**, and **7 Playwright tests** with **88 responsive checks**. These are controlled test results, not production rates or release approval.

## Resume bullets

- Built a Python 3.12/FastAPI and Next.js 16 observability workspace that unifies statistical drift, labeled performance, calibration, slice diagnostics, alerts, and DuckDB history for tabular classifiers.
- Designed synthetic benchmarks showing a **20.61-point** accuracy drop with **0/8** flagged input features and a small-business slice drop from **70.31% to 12.22%**, with support and uncertainty shown alongside results.
- Implemented local owner authentication, CSRF and Host checks, bounded ingestion, persistent reports, and four CI gates; measured a held-out alert tradeoff from **34/100 to 3/100** stable actionable batches while documenting the failed strict image security gate.

## Limits and release status

The project uses synthetic data and heuristic diagnostic thresholds. Its associations do not establish causation, concept drift, or fairness certification. Missing or delayed labels prevent confirmed performance and error claims. Exported aggregates can remain sensitive. It supports one local owner, one backend worker, and one DuckDB writer; it has no tenant isolation or public TLS deployment. Hosted image scans still report unresolved high findings, so stable release readiness is **blocked**. `pyproject.toml` declares MIT, but there is no standalone `LICENSE` file; no reuse terms are changed here.

## Ten likely interview questions

1. **Why can accuracy fall when no input feature is flagged?** Input tests compare measured feature distributions, not the correctness of predictions. A changed outcome relationship, data pipeline, label process, or model behavior could affect accuracy; this synthetic case does not isolate a cause.
2. **How do you distinguish numerical and categorical drift?** Numerical features use two-sample KS tests plus PSI, Jensen–Shannon, and Wasserstein effects; categorical features use chi-square and distribution effects. Benjamini–Hochberg correction is applied within documented test families.
3. **Why report effect sizes alongside p-values?** A small p-value can reflect sample size even when practical change is small. Distribution effects provide scale and context for investigation.
4. **How does DriftLens handle missing labels?** It still evaluates quality and input/output distributions. Accuracy, calibration, and confirmed failures become unavailable or limited-visibility results rather than false zeroes.
5. **What makes a high-confidence error “confirmed”?** It needs a labeled record with a prediction above the configured confidence threshold and a mismatch with ground truth. Unlabeled predictions are excluded from both numerator and eligible denominator.
6. **Why inspect slices when overall accuracy is available?** Aggregate accuracy can mask concentrated harm. Slice support, complement gaps, confusion matrices, and Wilson intervals show whether a local pattern is measured with enough data to investigate.
7. **What does ECE measure, and what can it miss?** Expected calibration error summarizes confidence-versus-observed-frequency gaps across bins. It depends on binning and label coverage, so DriftLens also shows reliability bins, sparse-bin warnings, Brier score, and log loss.
8. **How reliable are the alert thresholds?** They are frozen heuristics evaluated on controlled synthetic batches. The held-out tradeoff reduced stable actionable alerts but missed more mild degradation; it has not been validated as a production operating point.
9. **Why one FastAPI worker and DuckDB?** DuckDB gives simple local persistence and analytical queries. A single writer avoids file-level write contention; replicas or concurrent writers would require a different storage and coordination design.
10. **What blocks production release?** The strict Trivy image gate fails on unresolved high findings. The design also lacks tenant isolation and public TLS controls, and synthetic evidence cannot establish field performance. Functional CI success is a separate claim from release approval.

For reproducibility, use the [local runbook](operations-phase-d.md), [demo guide](demo-guide.md), [frozen policy](alert_policies.md), [scientific protocol](research/scientific-reliability-protocol.md), and [security assessment](security/phase-e1-1-rollback.md).
