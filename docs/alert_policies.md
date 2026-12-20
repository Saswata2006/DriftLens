# DriftLens Alert Policies, Status Precedence & Recommendations (Day 4)

This document defines the evidence-based alert rules, overall monitoring status precedence, and deterministic recommendation logic implemented in `backend/engines/alerts/` and `backend/engines/orchestration.py`.

---

## 1. Alert Severity Levels & Domains

- **Severities**: `info`, `warning`, `high`, `critical`.
- **Domains (`AlertType`)**: `data_quality`, `input_drift`, `model_output_drift`, `model_performance`, `calibration`, `slice_performance`, `monitoring_availability`.
- Every alert has a deterministic `alert_id` (for deduplication), observed value, threshold, sample support, and recommended action.
- **Sparse-Bin MCE Guard**: A calibration MCE deterioration driven by sparse bins (`count < sparse_bin_min_count`, default `30`) emits an `info` reliability notice and **never** independently triggers a `critical` alert.
- **Reference/current uncertainty**: high classification severity requires a supported accuracy drop (non-overlapping 95% Wilson intervals for independent batches) or F1 decline exceeding an approximate multinomial delta-method margin with at least 10 observations per actual class in each batch. The metric comparisons and their heuristic degradation flags remain visible even when an alert stays at warning.
- **Slice Alert Capping**: Per-slice performance alerts are capped at `max_slice_alerts = 10`, with `slice_alerts_truncated` and `total_slice_alerts_before_cap` preserved.
- Slice alerts are ordered by severity before display capping. `counts_by_severity`
  and `total_alerts` count all generated alerts, including omitted slice alerts;
  overall status uses these complete counts. The returned `alerts` list may be
  shorter than `total_alerts`.
- **Missing Labels**: Missing ground truth is an information limitation (`info`/`warning`), never evidence of model failure.
- High-confidence error-rate alerts require at least `min_hc_support_for_alert`
  eligible high-confidence labeled observations. Rates at or above 0.15 produce
  high severity; rates at or above 0.30 produce critical severity. A value
  immediately below a threshold stays in the lower severity band. Other
  documented drift and slice alert thresholds use inclusive `>=` or `<=`
  comparisons as appropriate to their direction; low evaluation coverage uses
  strict `<`. These are heuristic rules, not significance tests.

### Exact alert-rule boundaries

| Rule input | Trigger at equality | Result |
| --- | --- | --- |
| Input drift evaluation coverage | No (`coverage < min_input_drift_coverage`) | Warning below the minimum |
| Significant feature PSI | Yes (`psi >= 0.50`) | High; below 0.50 is warning when the feature status is already significant |
| Slice error contribution | Yes (`share >= slice_min_error_contribution_alert`) | Warning only when error share also exceeds share of labeled records by at least `slice_min_excess_error_contribution` (default 0.10) |
| Slice accuracy drop | Yes (`reference - current >= accuracy_degradation_threshold`) | High only when independent reference/current 95% Wilson accuracy intervals do not overlap |
| Slice accuracy gap versus overall | Yes (`gap <= -overall_gap_threshold`) | Warning; high requires a gap at least twice the threshold, newly widened by at least the threshold, and separated reference/current slice accuracy intervals |
| Slice accuracy gap versus complement | Yes (`gap <= -complement_gap_threshold`) | Warning, only if the overall-gap rule did not fire |
| Label coverage spread across evaluated slices | Yes (`spread >= 25` percentage points) | Warning |
| Sparse nonempty calibration bin | No (`count < sparse_bin_min_count`) | A degraded MCE alone is info below the minimum, warning at or above it |
| Slice alert display cap | Truncates only when `count > max_slice_alerts` | Full counts and overall status retain omitted alerts |

Dataset drift status, model-output drift flags, and degraded metric flags are
computed by earlier engines. Day 4 consumes those results; it does not apply a
second numerical threshold to them. Two degraded performance metrics trigger a
combined finding, escalated to high only with the independent-batch accuracy or
F1 evidence above; ECE plus Brier deterioration triggers a high calibration
alert. `SliceConfig.f1_degradation_threshold` is deprecated in the API schema:
old persisted reports and request payloads remain readable, but it does not
trigger a slice F1 alert. F1 changes remain visible in slice analysis. A
standalone alert based only on this heuristic threshold would add overlapping
tests on small or sparse slices without class-aware uncertainty evidence.
Changing this compatibility value has no effect; callers should not use it
to control alert behavior.

---

## 2. Overall Monitoring Status Precedence

`determine_overall_status` evaluates statuses in strict order:
1. **`invalid_input`**: Blocking data quality errors in reference or current dataset (overrides all metrics).
2. **`critical`**: Any `critical` alert (e.g., confirmed high-confidence error rate $\ge 30\%$ with sufficient support).
3. **`action_required`**: Any `high` alert (e.g., material performance degradation, hidden slice failure, significant dataset-level drift). *Limited visibility never suppresses serious alerts.*
4. **`insufficient_data`**: Input drift `evaluation_coverage < min_input_drift_coverage` (`0.50`) or 0 evaluated features.
5. **`limited_visibility`**: Current or reference ground-truth labels unavailable or insufficient; a performance comparison cannot be verified.
6. **`warning`**: Any `warning` alert.
7. **`healthy`**: Quality passed, labeled, and zero warning/high/critical alerts.

---

## 3. Evidence-Based Recommendation Engine

### Controlled stable-batch diagnostic

`python scripts/stable_alert_diagnostic.py --count 20 --first-seed 1000`
uses predetermined seeds 1000–1019, the unchanged 5,000-row reference,
and the existing stable synthetic population rule for twenty independent
2,000-row current batches. The generated JSON is written under `reports/`.
Observed before any threshold tuning: 9 warning and 11 action-required runs;
11/20 had at least one high alert, none had critical alerts. Mean full alert
count was 22.7 (range 18–30); 16/20 had a sparse MCE-bin warning. Displayed
high alert rules most often involved slice-versus-overall accuracy gaps (7 runs),
then F1 degradation (3), combined degradation (2), and slice accuracy drop (2).
These are exploratory synthetic sampling observations, not production false-positive
rates. Stable-generating batches can contain existing weak segments, and overlapping
slices amplify alert volume. No seeds or heuristic thresholds were changed to
reduce these findings.

The independent scientific reliability experiment, frozen policy and held-out
evaluation are documented in [the research protocol](research/scientific-reliability-protocol.md).
Wilson interval non-overlap is conservative and is not a simultaneous coverage
guarantee across overlapping or adaptively discovered slices. The F1 delta
method is approximate, especially with rare classes. Neither establishes
concept drift or a causal slice explanation. Historical stored alerts are
preserved rather than recalculated under the new policy. New alert summaries
carry `policy_version: evidence_v2`; reports without that field parse as
`legacy_v1` for historical comparison.

The historical 20-seed diagnostic reported 11/20 actionable batches (55%)
with a fixed reference and 2,000-row batches. On the independent paired
100-batch held-out set, the original policy was actionable on 34/100 batches
(34%; Wilson 95% CI 25.5–43.7%) and the frozen C3 policy on 3/100 (3%; CI
1.0–8.5%). The paired comparison had 31 actionable-to-nonactionable changes
and none in the reverse direction. The C3 mean raw alert count was 7.07,
above the proposed target of five. Mild degradation detection declined from
8/10 to 6/10; other failure families used only ten held-out batches apiece.
These are synthetic experiment results, not production false-alert rates or
universal detection guarantees. Failure-family confidence intervals are wide.
No alert grouping was implemented, so grouped alert counts are not reported.

Recommendations are deterministic and rule-based:
- **Blocking quality errors** $\rightarrow$ validate upstream contracts / serving probability export.
- **Missing labels** $\rightarrow$ collect or reconcile delayed ground-truth outcomes.
- **Input drift without degradation** $\rightarrow$ investigate covariate shift and continue monitoring (never auto-retrain on drift alone).
- **Degradation without input drift** $\rightarrow$ inspect outcome relationships, label quality, pipeline transformations, and weak slices.
- **Calibration deterioration** $\rightarrow$ inspect reliability bins and evaluate post-hoc recalibration on held-out labeled data.
- **Weak supported slice** $\rightarrow$ inspect representation, sample support, error types (FP vs FN), and within-slice drift (never auto-adjust thresholds for demographic groups).
