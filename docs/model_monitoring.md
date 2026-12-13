# DriftLens Model Performance, Calibration & Silent Failure Monitoring (Day 3)

This document defines the model-agnostic performance, probability calibration, model-output drift, and silent failure monitoring capabilities implemented in `backend/engines/monitoring/`.

> **Important Epistemic Disclaimers**
> - **High confidence is not proof of correctness.** A model can be both highly confident and systematically wrong.
> - **Unlabeled predictions cannot be confirmed as model failures.** Suspicious or high-confidence unlabeled records are never counted as confirmed errors.
> - **Partial ground truth can introduce selection bias.** Labeled subsets (e.g., 35% delayed feedback) may not represent the full production batch.
> - **Performance degradation is not automatically evidence of concept drift.**
> - **Drift and degradation do not automatically justify retraining.**
> - **Synthetic benchmarks are not production validation.**

---

## 1. Monitoring Capabilities & Modes

`detect_monitoring_capabilities` inspects the `DataContract` and dataset label availability:
- `features_only`: Feature drift only; prediction, performance, calibration, and silent failure modules are `unavailable`.
- `features_and_predictions` (or `full` with unlabeled current batch): Output drift (prediction, probability, confidence) is available; unlabeled performance/calibration/failure confirmation remain `unavailable`.
- Partial ground truth: Performance, calibration, and silent failure detection run on eligible labeled records (`label_coverage_pct` reported; comparability warnings emitted when coverage is low or differs from reference).
- Fully labeled: Full evaluation and reference-vs-current comparison.

Blocking data quality failures (`validation_passed = False`) block trustworthy performance, calibration, and failure reporting (`blocked_by_quality`) rather than silently dropping invalid rows.

---

## 2. Positive-Class Probability vs. Predicted-Class Confidence

- `probability_column` always represents \(p = P(y = \text{positive\_label})\).
- **Predicted-class confidence** is defined relative to the **supplied** predicted label \(\hat{y}\) (never reconstructed using a 0.5 threshold):
  $$\text{confidence} = \begin{cases} p & \text{if } \hat{y} = \text{positive\_label} \\ 1 - p & \text{if } \hat{y} = \text{negative\_label} \end{cases}$$
- Predicted-class confidence is distinct from \(\max(p, 1 - p)\) and can be strictly below `0.5` when custom decision thresholds are used.

---

## 3. Classification & Calibration Mathematics

- **Confusion Matrix**: 2x2 matrix ordered `[[TN, FP], [FN, TP]]` over `[negative_label, positive_label]`.
- Undefined precision, recall, specificity, balanced accuracy, F1, MCC, ROC-AUC,
  and Average Precision are reported as `null` when their required denominator
  or class support is absent. This differs from some scikit-learn zero-value
  conventions. Accuracy, Brier, and clipped log loss require eligible labeled
  observations. Probability and prediction columns are both required by the
  current contract for output monitoring; one-sided missing outputs block the
  unified report instead of silently producing partial comparisons.
- **Classification Metrics**: Accuracy, Balanced Accuracy, Precision, Recall, Specificity, F1-score, Matthews Correlation Coefficient (MCC), ROC-AUC, Average Precision (`sklearn.metrics.average_precision_score`, distinct from trapezoidal PR-AUC), Brier Score, and Binary Log Loss (with `log_loss_eps = 1e-15` clipping). Undefined denominators return `None` (`null` in JSON) with explicit `unavailable_reasons`.
- **Probability Calibration**: Evaluates \(P(y = \text{positive\_label})\) across `calibration_bins` (default `10`) equal-width bins in `[0, 1]`. Empty bins retain `None` for observed frequency and gap (never substituted with `0`).
  $$\text{ECE} = \sum_{b:\, n_b > 0} \frac{n_b}{N} |\text{obs}_b - \text{conf}_b|, \qquad \text{MCE} = \max_{b:\, n_b > 0} |\text{obs}_b - \text{conf}_b|$$
  *Sensitivity note*: ECE depends on bin count, sample size, and label availability.
  MCE is especially sensitive to sparse bins. The report warns when the bin
  determining MCE has fewer than 30 observations; the MCE value is unchanged.
  If bins tie for MCE, the lowest-index bin is named in the warning.

---

## 4. Silent Failure Detection & Performance Comparison

- **Confirmed High-Confidence Failure**: Ground truth is available, \(\hat{y} \neq y\), and \(\text{confidence} \ge \text{high\_confidence\_threshold}\) (default `0.90`). Exported records are sorted deterministically by confidence descending, then source row index ascending, and bounded by `max_failure_records` (default `25`).
  `row_index` is the zero-based position in the input DataFrame, independent of
  its pandas index labels, even after filtering. Aggregate counts use all eligible
  records; `failure_records_truncated` and `omitted_failure_record_count` state
  when the exported list is shorter. The configured export limit must be at
  least one.
- **Performance Comparison**: Compares reference vs. current metrics using metric-specific heuristic tolerances (`higher_is_better` vs. `lower_is_better` for Brier score, log loss, ECE, MCE). Relative change is `None` for signed MCC or reference magnitudes below `1e-6`; absolute changes remain available. These flags are not significance tests and can fire under sampling variation.

---

## 5. Day 3 Synthetic Monitoring Scenarios

1. `monitoring_stable` (seed 201, `MSTA-`): Baseline population & outcome process.
2. `monitoring_performance_degradation` (seed 202, `PDEG-`): Baseline features + shifted outcome risk (`+1.65` logit + 12% outcome flips).
3. `monitoring_high_confidence_failures` (seed 203, `HCFL-`): Injected 60 high-confidence false positives and 60 high-confidence false negatives.
4. `monitoring_miscalibration` (seed 204, `MCAL-`): Overconfident probability sharpening (`T = 0.25`).
5. `monitoring_partial_labels` (seed 205, `PART-`): 65% of ground-truth labels masked as `NaN` (35% coverage).
