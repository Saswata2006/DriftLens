# DriftLens Monitoring Data Contract

This document defines the model-agnostic data contract for DriftLens tabular binary classification monitoring (`backend/app/schemas/data_contract.py`).

## 1. Design Principles

1. **Model-Agnostic Explicitness**: DriftLens does not inspect model weights or infer schema roles from column names or dtypes. Every feature and metadata column must be explicitly declared.
2. **Metadata Exclusion**: Identifier, timestamp, probability, prediction, and ground-truth columns are strictly excluded from model feature lists (`numerical_features` and `categorical_features`).
3. **No Implicit Numerical Feature Inference**: Not every numerical column in a CSV (e.g., numeric IDs, timestamps, or probabilities) is a model feature. Only columns listed in `numerical_features` or `categorical_features` are treated as features.
4. **Positive-Class Probability Semantics**: `probability_column` always represents the predicted probability of the configured `positive_label` (default `1`).
5. **No 0.5 Threshold Assumption**: DriftLens never assumes that `prediction_column` was derived by thresholding `probability_column` at `0.5`. Supplied predictions are validated as-is against `{negative_label, positive_label}`.
6. **Delayed & Partial Ground Truth Support**: Missing ground-truth labels (partial coverage, 0% coverage, or an absent ground-truth column in production batches) are supported and reported as non-blocking warnings rather than validation failures.

## 2. Configurable Fields

| Field | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `task_type` | `"binary_classification"` | `"binary_classification"` | Fixed initial scope for Day 1. |
| `monitoring_mode` | `MonitoringMode` | `"full"` | Active monitoring mode (`features_only`, `features_and_predictions`, `full`). |
| `record_id_column` | `str \| None` | `None` | Optional unique row identifier. Checked for duplicates when configured. |
| `numerical_features` | `list[str]` | `[]` | Explicit list of numerical model feature columns. |
| `categorical_features` | `list[str]` | `[]` | Explicit list of categorical model feature columns. |
| `probability_column` | `str \| None` | `None` | Column containing predicted probabilities in `[0, 1]` for `positive_label`. |
| `prediction_column` | `str \| None` | `None` | Column containing predicted binary class labels. |
| `ground_truth_column` | `str \| None` | `None` | Optional column containing ground-truth binary class labels. |
| `timestamp_column` | `str \| None` | `None` | Optional event or inference timestamp column. |
| `positive_label` | `int \| float \| str` | `1` | Value representing the positive class. |
| `negative_label` | `int \| float \| str` | `0` | Value representing the negative class. |

## 3. Monitoring Modes

| Mode | Required Columns | Use Case |
| :--- | :--- | :--- |
| `features_only` | Declared feature columns (plus optional ID/timestamp if configured) | Upstream covariate/data quality monitoring without model outputs. |
| `features_and_predictions` | Features + `probability_column` + `prediction_column` | Production monitoring where predictions exist but ground truth is unavailable. |
| `full` | Features + `probability_column` + `prediction_column` + `ground_truth_column` | Reference baselines and labeled evaluation batches (partial/0% label coverage in current batches is still valid). |

## 4. Validation Rules

### Blocking Errors (`is_valid = False`)
- Empty dataset (0 rows).
- Missing required columns for the active monitoring mode.
- Duplicate column names in CSV headers (checked prior to pandas column mangling).
- Feature schema mismatches between reference and current datasets.
- Duplicate `record_id_column` values.
- Numerical conversion failures or infinite values (`inf`, `-inf`) in numerical features or `probability_column`.
- Probabilities outside `[0, 1]`.
- Invalid labels outside `{negative_label, positive_label}` in `prediction_column` or `ground_truth_column`.

### Non-Blocking Warnings (`is_valid = True`)
- Missing values (`NaN`) in feature or metadata columns.
- Duplicate rows.
- Constant columns (single unique non-null value).
- Unexpected categorical values in the current dataset not present in the reference dataset.
- Additional undeclared columns present in the CSV.
- Partial or zero ground-truth label coverage.
