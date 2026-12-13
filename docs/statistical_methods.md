# DriftLens Statistical Methods (Day 2)

This document details the mathematical definitions, statistical assumptions, multiple-testing corrections, and decision policies implemented in the DriftLens statistical data drift engine (`backend/engines/drift/`).

> **Important Epistemic Disclaimers**
> - **Data drift is not proof of concept drift.** A shift in input feature distributions \(P(X)\) does not prove that \(P(Y \mid X)\) has changed.
> - **Data drift is not proof of performance degradation.** A model may generalize robustly across shifted covariates, or degrade without covariate shift.
> - **Drift does not automatically require retraining.** Alerts should trigger investigation (data quality, slice behavior, delayed labels) rather than blind retraining.
> - **PSI thresholds are configurable heuristics.** Defaults (`0.1` moderate, `0.25` significant) are industry rules of thumb, not universal statistical laws.
> - **Synthetic scenario results are not real-world production evidence.**

---

## 1. Metric Selection by Feature Type

| Feature Type | Hypothesis Test (Primary) | Descriptive Effect-Size & Distance Metrics |
| :--- | :--- | :--- |
| **Numerical** | Two-sample Kolmogorov-Smirnov (KS) test | Population Stability Index (PSI), Wasserstein-1 distance (raw & scale-normalized), Jensen-Shannon distance (base 2) |
| **Categorical** | Pearson Chi-square contingency test | Categorical PSI, Jensen-Shannon distance (base 2), unseen/disappeared/rare category tracking |

---

## 2. Numerical Drift Metrics

### 2.1 Histogram Binning & Smoothing (`distribution.py`)
1. **Reference-Derived Quantile Bins**: Bin edges are computed from reference data at `np.linspace(0, 1, num_bins + 1)` (default `num_bins = 10`).
2. **Duplicate Edge Handling**: `np.unique(edges)` collapses duplicate quantile edges (e.g., zero-inflated features) rather than failing. If all reference values are identical (`len(unique_edges) < 2`), the engine constructs two bins: `[== constant, != constant]`.
3. **Out-of-Range Current Values**: Outer edges are extended to `(-inf, internal_edges..., +inf)` so current values outside `[ref_min, ref_max]` are **never silently discarded**; their exact counts (`out_of_range_low_count`, `out_of_range_high_count`) are reported explicitly.
4. **Smoothing & Normalization**: Each bin proportion \(p_i\) is smoothed by adding \(\epsilon\) (default `1e-6`) and re-normalizing:
   $$\tilde{p}_i = \frac{p_i + \epsilon}{\sum_j (p_j + \epsilon)}$$
   This guarantees \(\tilde{p}_i > 0\) and \(\sum_i \tilde{p}_i = 1\).

### 2.2 Population Stability Index (PSI)
$$\text{PSI} = \sum_{i=1}^{K} (\tilde{p}_{\text{cur}, i} - \tilde{p}_{\text{ref}, i}) \ln\left(\frac{\tilde{p}_{\text{cur}, i}}{\tilde{p}_{\text{ref}, i}}\right)$$
PSI is nonnegative and finite for strictly positive normalized distributions.

### 2.3 Jensen-Shannon Divergence vs. Distance (Base 2)
Let \(M = \frac{1}{2}(P + Q)\). Using base-2 logarithms:
$$\text{JSD}_2(P \parallel Q) = \frac{1}{2} D_{\text{KL}, 2}(P \parallel M) + \frac{1}{2} D_{\text{KL}, 2}(Q \parallel M)$$
**Jensen-Shannon distance** is \(\sqrt{\text{JSD}_2(P \parallel Q)}\), which is a true symmetric metric bounded in \([0, 1]\).

### 2.4 Two-Sample Kolmogorov-Smirnov (KS) Test
$$D = \sup_x |F_{\text{ref}}(x) - F_{\text{cur}}(x)|$$
Computed on finite observations only (`np.isfinite`). Limitations:
- **Sample-size sensitivity**: With large \(N\), tiny, practically irrelevant shifts yield very small p-values.
- **Tied observations**: Exact KS p-values assume continuous distributions; heavy ties make p-values approximate.

### 2.5 Wasserstein-1 Distance
Computes Earth Mover's Distance in original feature units. An optional normalized distance divides by the reference IQR (falling back to reference standard deviation if IQR is 0, or `None` if reference scale is 0).

---

## 3. Categorical Drift Metrics

- **Category Alignment**: Uses the union of reference and current categories \(U = C_{\text{ref}} \cup C_{\text{cur}}\).
- **Cardinality Guard**: If \(|U| > \text{max\_categorical\_cardinality}\) (default `50`), the feature is marked `unavailable` rather than producing noisy sparse tables.
- **Chi-Square Assumption Check (Cochran's Rule)**: The significance test is only reported when:
  1. \(|U| \ge 2\) (not a constant category),
  2. All expected cell counts are \(\ge 1.0\), and
  3. At most `chi2_max_low_expected_pct` (default `20%`) of cells have expected count \(< 5.0\).
  When assumptions fail, `chi2_p_value` is withheld (`None`) — never invented — while descriptive PSI and JS distance remain available.

---

## 4. Multiple Hypothesis Testing (Benjamini-Hochberg FDR)

Within each monitoring run, valid primary feature-level p-values (KS for numerical, Chi-square for categorical) form a single testing family of size \(m\).
1. Sort valid p-values ascending: \(p_{(1)} \le p_{(2)} \le \dots \le p_{(m)}\).
2. Compute step-up adjusted values enforcing monotonicity from \(m\) down to \(1\):
   $$q_{(i)} = \min\left(1,\ \min_{j \ge i} \frac{m \cdot p_{(j)}}{j}\right)$$
3. Missing or invalid p-values are excluded from \(m\) and remain `None`.
4. Descriptive metrics (PSI, Wasserstein, JS distance) do not produce p-values and are never subjected to FDR adjustment.

---

## 5. Missing-Data Policy

- **Numerical features**: Non-finite values (`NaN`, `inf`, `-inf`, non-numeric strings) are excluded before distribution and KS computation; `reference_missing_count`, `current_missing_count`, `reference_excluded_count`, and `current_excluded_count` are reported.
- **Categorical features**: Controlled by `missing_value_policy`:
  - `exclude` (default): Drops `NaN` values and records missing/excluded counts.
  - `as_category`: Maps `NaN` to `"__MISSING__"` so shifts in missingness itself are tracked.

---

## 6. Drift Decision & Aggregation Policy

1. **Sample Sufficiency**: Features with fewer than `min_samples` (default `30`) valid observations in either dataset are marked `insufficient_data` (never `stable`).
2. **Feature-Level Decision** (combining FDR-adjusted significance `adj_p < alpha` and practical effect sizes):
   - `significant_drift` (`high`): Statistically significant (`adj_p < alpha`) AND strong practical effect (`PSI >= 0.25` or `JS >= 0.20`), OR strong descriptive effect when hypothesis testing is unavailable.
   - `moderate_drift` (`moderate`/`low`): Statistically significant with moderate practical effect (`PSI >= 0.10`, `JS >= 0.10`, or `KS >= 0.10`), OR descriptive effect exceeding thresholds without statistical significance.
   - `stable` (`none`): Neither practically nor (when combined with effect size) meaningfully shifted.
3. **Dataset-Level Aggregation**:
   - `drift_share = drifted_features / evaluated_features` (excluding `insufficient_data` and `unavailable`).
   - `evaluation_coverage = evaluated_features / total_features`.
   - If `evaluated_features == 0` or `evaluation_coverage < 0.5` without drift, the dataset is marked `unavailable` or `insufficient_data` rather than `stable`.
   - Metadata columns (`record_id`, `timestamp`, `probability`, `prediction`, `actual`) are never evaluated as input features.
   - Coverage below 50% yields `insufficient_data` even if the evaluated subset drifts.
     With adequate coverage, any significant feature yields at least moderate
     dataset drift; significant dataset drift requires at least one significant
     feature and drift share at or above the configured threshold (default 30%).
     Thus two of eight drifted features (25%) produce moderate dataset drift.
   - `dataset_status` describes statistical drift only. `quality_blocking_errors`
     and the two quality validity flags describe input validity separately.
     The CLI prints `INVALID INPUT` and exits 2 when blocking quality errors
     exist, even if the statistical drift status is `stable`. Warnings such as
     missing labels do not block analysis.

BH adjustment targets false discovery rate under independent or suitable
positive dependence assumptions. Arbitrarily dependent feature tests do not
inherit an unconditional FDR guarantee. The category missing marker is kept
distinct from literal `__MISSING__` values and non-string category values.
Normalized Wasserstein is reference-scale-relative and can exceed one.
