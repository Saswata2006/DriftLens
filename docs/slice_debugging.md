# DriftLens Slice-Based Model Debugging (Day 4)

User-defined slices share the configured total evaluation budget with automatic
slices. Definitions referring to features outside the data contract are rejected.
Automatic numerical slice identifiers hash the full validated interval condition,
so rounded display labels do not determine identity. Within-slice input drift is
implemented when enabled and bounded by `max_within_slice_drift_analyses`.

This document describes the slice definition, automatic discovery, minimum-support reliability policies, and exploratory ranking implemented in `backend/engines/slicing/`.

> **Important Epistemic Disclaimers**
> - **Slice associations are NOT causal explanations, fairness certification, or proof of discrimination.**
> - **Slices may overlap.** A single record can belong to multiple 1D or 2D slices; therefore, `error_contribution_share` values must **never** be summed across slices.
> - **Wilson confidence intervals** assume suitable i.i.d. sampling within a slice and do not provide simultaneous guarantees across adaptively discovered slices.
> - **Synthetic scenario results are not real-world production evidence.**

---

## 1. Slice Definitions & Boundary Semantics

Slices are represented by `SliceDefinition` and `SliceCondition` using explicit validated operators (`eq`, `interval`, `is_missing`) — never `eval` or arbitrary query strings.
- **Type preservation**: Exact equality (`eq`) preserves type distinctions (e.g., string `"NaN"` never collides with `np.nan`, and `bool` never collides with `int`).
- **Numerical intervals**: Half-open `[lower, upper)` middle bins with open-ended outer bins `(-inf, edge_1)` and `[edge_{k-1}, +inf)` so out-of-range current observations are always covered.
- **2-feature conjunctions**: Supported via user-defined `SliceDefinition`s; automatic discovery generates 1D slices only.
- **Metadata exclusion**: IDs, timestamps, probabilities, predictions, and ground-truth labels are strictly excluded from automatic slice discovery.

---

## 2. Automatic Slice Discovery & Shared Boundaries

- **Numerical features**: Reference-derived quantile boundaries (`numerical_quantile_bins = 4` by default) are computed on finite reference values, deduplicated, and applied identically to reference and current datasets. Constant reference features produce `(-inf, c)`, `[c, c]`, `(c, +inf)`. Missing-value segments are added when `NaN`s exist.
- **Categorical features**: Discovered from the union of reference and current categories (preserving unseen and disappeared categories) plus missing-value segments when present.
- **Budgets & Determinism**: Bounded by `max_features_considered = 20`, `max_slices_per_feature = 10`, and `max_total_evaluated_slices = 100`. Skipped or truncated slices are recorded in `skipped_slices`.

---

## 3. Minimum Support & Statistical Reliability

Default heuristic thresholds (`SliceConfig`):
- `min_slice_records = 50` (per dataset)
- `min_labeled_slice_records = 50` (per dataset)
- `min_class_observations = 10` (both positive and negative actuals in current slice)
- `wilson_confidence_level = 0.95`

Support statuses: `supported`, `insufficient_reference_support`, `insufficient_current_support`, `insufficient_ground_truth`, `insufficient_class_support`, `invalid_input`.
Slices lacking the support required for a particular ranking criterion are
excluded from that ranking. A newly appearing segment can have insufficient
reference support yet qualify for current-only accuracy ranking when its
current record and label counts meet their thresholds. This is descriptive,
not a reference-current degradation claim.

Ranking eligibility is metric-specific: current accuracy needs current record and
labeled support; reference-current drops also need reference record and labeled
support; F1 ranking additionally needs both actual classes in the current slice.
High-confidence error-rate ranking requires at least the configured labeled-slice
minimum in its high-confidence eligible population. Newly appearing segments can
rank on supported current-only accuracy even when reference comparison is unavailable.
All ranking is exploratory; overlapping and adaptively discovered slices create
multiple-comparison sensitivity. Unsupported slice metrics may still be shown
descriptively with explicit support status and must not generate severe claims.

---

## 4. Exploratory Ranking & Population Shifts

- Supported slices are ranked deterministically (`rank_slices`) by `lowest_accuracy`, `lowest_f1`, `largest_accuracy_drop`, `largest_f1_drop`, `largest_overall_accuracy_gap`, `largest_complement_accuracy_gap`, `highest_hc_error_rate`, or `highest_error_contribution`, capped at `max_ranked_slices = 20`.
- Population composition shifts (`reference_share`, `current_share`, `share_diff_pp`) are tracked separately from within-slice performance degradation and bounded within-slice input drift (excluding the slice-defining feature).
- Uneven ground-truth coverage across slices triggers `slice_label_coverage_spread` warnings to highlight potential selection bias.
