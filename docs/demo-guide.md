# DriftLens recruiter demonstration

## 30-second pitch

“DriftLens is a batch diagnostic workspace for tabular binary classifiers. It compares reference and current datasets, then connects data drift with model performance, calibration, high-confidence errors and population slices. Two synthetic examples show the value: one loses 20.61 accuracy points with no flagged input drift, while another loses 58.09 points in a small-business slice that aggregate accuracy partly hides. It runs locally with Next.js, FastAPI and DuckDB; release security approval is still blocked by image findings.”

## Start the local stack

Use the unmerged `feat/production-hardening` branch with Docker Desktop running and ports 3000/8000 free. From a clone, run `git switch feat/production-hardening`, then [initialize the owner](operations-phase-d.md#authentication-and-startup). The required Python 3.12 lock install, Argon2 hash generation, and Compose startup commands are in that runbook. After setting the owner environment variables:

```bash
docker compose up --build -d
docker compose ps
```

Wait until both services are healthy. Sign in at <http://127.0.0.1:3000/login>; API health and readiness are <http://127.0.0.1:8000/health> and <http://127.0.0.1:8000/ready>. API docs require an owner session. Stop safely with `docker compose down`; the named DuckDB volume remains. See [deployment](deployment.md) and the [operations runbook](operations-phase-d.md) for backup, recovery, ports and CORS.

## Two-minute walkthrough

1. Open **New Monitoring Run → Synthetic Demo Lab** and run `monitoring_performance_degradation`.
2. Show **Overview**: accuracy **71.96% → 51.35%**, **0/8** flagged inputs, **43 evidence_v2** alerts, **critical** status.
3. Open **Silent Failure Inspector** and **Calibration Lab**: **50/147** high-confidence errors and ECE approximately **0.018040 → 0.298506**.
4. Run `slice_hidden_failure`, then open **Slice Debugger**: small-business accuracy **70.3125% → ~12.22%** on **512 → 180** records, while overall accuracy moves **71.96% → 66.85%**.
5. Show **Run History** and explain that reports persist across container restarts.

## Five-minute technical walkthrough

1. Explain the [CSV contract](data_contract.md), quality checks, bounded uploads and model-agnostic supplied predictions.
2. In **Data Drift Explorer**, show per-feature tests, effect sizes and multiple-testing correction; note that no flagged drift is not proof of stable model behavior.
3. In **Model Performance**, show the degradation, F1 and confusion matrix. In **Silent Failure Inspector**, distinguish eligible high-confidence predictions from confirmed errors, which require labels.
4. In **Slice Debugger**, show the small-business confusion matrix `[[15,62],[96,7]]`, **23.83%** error contribution, **~8.21%–17.81%** Wilson accuracy interval and **action_required** status. Explain support requirements and that the association is not causal or a fairness certificate.
5. In **Calibration Lab** and **Alert Center**, connect probability reliability and observed evidence to diagnostic severity. Finish with history comparability safeguards, JSON export and the [security register](security/container-scans.md).

## Interview prompts

**What happens without labels?** Quality and input/output drift remain available, but accuracy, calibration and confirmed failure metrics cannot be established; the report marks limited visibility rather than inventing outcomes.

**Are input drift, performance degradation and concept drift equivalent?** No. Input drift describes measured feature-distribution change; performance degradation describes worse observed predictions against labels. Concept drift concerns a changed feature/outcome relationship and is not proved by either synthetic result alone.

**Why use Wilson intervals and slice support gates?** They expose sampling uncertainty and prevent unsupported slice metrics from being presented as robust comparisons.

**Why one backend worker?** DuckDB file-level write constraints make a single writer appropriate for this local design. Horizontal replicas require a different storage and coordination architecture.

**Is this production ready?** No. The branch has single-owner authentication, strict Host validation, session and CSRF protection, and localhost-only bindings, but no tenant isolation or TLS termination. The [latest hosted functional jobs](https://github.com/Saswata2006/DriftLens/actions/runs/50808295645) passed, while unresolved high image findings block the strict security gate. Synthetic experiments do not validate production thresholds or real-world behavior, and exported aggregates may be sensitive.

