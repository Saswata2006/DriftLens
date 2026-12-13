"""Data quality and schema validation engine for DriftLens.

Evaluates tabular datasets against a :class:`DataContract` and optional
reference dataset, producing a structured, JSON-serializable
:class:`DataQualityReport` that separates blocking validation errors from
non-blocking quality warnings.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from backend.app.core.logging import get_logger
from backend.app.schemas.data_contract import DataContract, LabelValue, MonitoringMode
from backend.app.schemas.quality import (
    DataQualityReport,
    IssueSeverity,
    ValidationIssue,
)

logger = get_logger(__name__)


def _count_invalid_labels(series: pd.Series, valid_labels: tuple[LabelValue, LabelValue]) -> int:
    """Count non-null values in ``series`` that do not match ``valid_labels``.

    Handles CSV mixed-type coercion (e.g., ``0``/``1`` read as ``"0"``/``"1"``
    when an invalid string is present in the same column, or ``int`` read as
    ``float`` when ``NaN``s are present).
    """
    non_null = series.dropna()
    if len(non_null) == 0:
        return 0

    numeric_targets: list[float] = []
    exact_targets: set[Any] = set()
    for lbl in valid_labels:
        exact_targets.add(lbl)
        if isinstance(lbl, (int, float)) and not isinstance(lbl, bool):
            numeric_targets.append(float(lbl))

    invalid_count = 0
    for val in non_null:
        if isinstance(val, bool):
            if val not in exact_targets or not any(
                isinstance(t, bool) and t is val for t in exact_targets
            ):
                invalid_count += 1
            continue

        if val in exact_targets:
            continue

        if numeric_targets:
            try:
                num_val = float(val)
                if math.isfinite(num_val) and any(num_val == target for target in numeric_targets):
                    continue
            except (TypeError, ValueError):
                pass

        invalid_count += 1

    return invalid_count


def _evaluate_numeric_series(series: pd.Series) -> tuple[pd.Series, int, int]:
    """Coerce a series to numeric and count conversion failures and infinities.

    Returns:
        Tuple of ``(coerced_numeric_series, conversion_failure_count, inf_count)``.
    """
    non_null_mask = series.notna()
    if non_null_mask.sum() == 0:
        return pd.to_numeric(series, errors="coerce"), 0, 0

    if pd.api.types.is_numeric_dtype(series):
        numeric = series.astype("float64")
        conversion_failures = 0
    else:
        coerced = pd.to_numeric(series, errors="coerce")
        conversion_failures = int((non_null_mask & coerced.isna()).sum())
        numeric = coerced.astype("float64")

    inf_count = int(np.isinf(numeric.dropna()).sum())
    return numeric, conversion_failures, inf_count


class DataQualityEngine:
    """Engine for validating tabular datasets and generating quality reports."""

    def evaluate(
        self,
        df: pd.DataFrame,
        contract: DataContract,
        *,
        reference_df: pd.DataFrame | None = None,
        dataset_role: str = "current",
    ) -> DataQualityReport:
        """Evaluate a dataset against a data contract and optional reference dataset.

        Args:
            df: Target :class:`pandas.DataFrame` to validate.
            contract: Configured :class:`DataContract`.
            reference_df: Optional reference dataset for schema compatibility and
                unseen-category checks.
            dataset_role: Label for the evaluated dataset (e.g. ``"reference"``
                or ``"current"``).

        Returns:
            Structured, JSON-serializable :class:`DataQualityReport`.
        """
        blocking_errors: list[ValidationIssue] = []
        warnings: list[ValidationIssue] = []

        row_count = int(len(df))
        column_count = int(len(df.columns))
        column_names = [str(col) for col in df.columns]
        detected_types = {str(col): str(df[col].dtype) for col in df.columns}

        # Empty dataset check
        if row_count == 0:
            blocking_errors.append(
                ValidationIssue(
                    code="EMPTY_DATASET",
                    severity=IssueSeverity.BLOCKING,
                    message="Dataset contains 0 rows.",
                )
            )

        # Missing & additional columns relative to contract
        expected_cols = contract.required_columns(include_ground_truth=False)
        missing_columns = [col for col in expected_cols if col not in df.columns]
        declared_cols = set(contract.required_columns(include_ground_truth=True))
        additional_columns = [col for col in column_names if col not in declared_cols]

        if missing_columns:
            blocking_errors.append(
                ValidationIssue(
                    code="MISSING_REQUIRED_COLUMNS",
                    severity=IssueSeverity.BLOCKING,
                    message=f"Missing required columns: {missing_columns}",
                    details={"missing_columns": missing_columns},
                )
            )

        if additional_columns:
            warnings.append(
                ValidationIssue(
                    code="ADDITIONAL_COLUMNS",
                    severity=IssueSeverity.WARNING,
                    message=f"Additional undeclared columns present: {additional_columns}",
                    details={"additional_columns": additional_columns},
                )
            )

        # Missing values per column
        missing_values: dict[str, int] = {}
        missing_value_percentages: dict[str, float] = {}
        for col in column_names:
            miss_cnt = int(df[col].isna().sum())
            missing_values[col] = miss_cnt
            miss_pct = round((miss_cnt / row_count) * 100.0, 4) if row_count > 0 else 0.0
            missing_value_percentages[col] = miss_pct
            if miss_cnt > 0 and col != contract.ground_truth_column:
                warnings.append(
                    ValidationIssue(
                        code="MISSING_VALUES",
                        severity=IssueSeverity.WARNING,
                        column=col,
                        message=(
                            f"Column '{col}' has {miss_cnt} missing values ({miss_pct:.2f}%)."
                        ),
                        details={"count": miss_cnt, "percentage": miss_pct},
                    )
                )

        # Duplicate rows
        duplicate_row_count = int(df.duplicated().sum()) if row_count > 0 else 0
        if duplicate_row_count > 0:
            warnings.append(
                ValidationIssue(
                    code="DUPLICATE_ROWS",
                    severity=IssueSeverity.WARNING,
                    message=f"Dataset contains {duplicate_row_count} duplicate rows.",
                    details={"count": duplicate_row_count},
                )
            )

        # Duplicate record IDs
        duplicate_record_id_count: int | None = None
        if contract.record_id_column and contract.record_id_column in df.columns:
            id_series = df[contract.record_id_column].dropna()
            duplicate_record_id_count = int(id_series.duplicated().sum())
            if duplicate_record_id_count > 0:
                blocking_errors.append(
                    ValidationIssue(
                        code="DUPLICATE_RECORD_IDS",
                        severity=IssueSeverity.BLOCKING,
                        column=contract.record_id_column,
                        message=(
                            f"Record ID column '{contract.record_id_column}' contains "
                            f"{duplicate_record_id_count} duplicate IDs."
                        ),
                        details={"count": duplicate_record_id_count},
                    )
                )

        # Constant columns
        constant_columns: list[str] = []
        if row_count > 1:
            for col in column_names:
                if col == contract.ground_truth_column and df[col].dropna().empty:
                    continue
                if df[col].dropna().nunique() <= 1 and df[col].notna().any():
                    constant_columns.append(col)
                    warnings.append(
                        ValidationIssue(
                            code="CONSTANT_COLUMN",
                            severity=IssueSeverity.WARNING,
                            column=col,
                            message=f"Column '{col}' has constant non-null values.",
                        )
                    )

        # Numerical conversion failures and infinite values
        numerical_conversion_failures: dict[str, int] = {}
        infinite_values: dict[str, int] = {}

        numeric_cols_to_check = list(contract.numerical_features)
        if (
            contract.monitoring_mode
            in (MonitoringMode.FEATURES_AND_PREDICTIONS, MonitoringMode.FULL)
            and contract.probability_column
        ):
            numeric_cols_to_check.append(contract.probability_column)

        parsed_numerics: dict[str, pd.Series] = {}
        for col in numeric_cols_to_check:
            if col not in df.columns:
                continue
            numeric_series, conv_fail, inf_cnt = _evaluate_numeric_series(df[col])
            parsed_numerics[col] = numeric_series
            if conv_fail > 0:
                numerical_conversion_failures[col] = conv_fail
                blocking_errors.append(
                    ValidationIssue(
                        code="NUMERICAL_CONVERSION_FAILURE",
                        severity=IssueSeverity.BLOCKING,
                        column=col,
                        message=(
                            f"Column '{col}' has {conv_fail} values that cannot be "
                            "converted to numeric."
                        ),
                        details={"count": conv_fail},
                    )
                )
            if inf_cnt > 0:
                infinite_values[col] = inf_cnt
                blocking_errors.append(
                    ValidationIssue(
                        code="INFINITE_VALUES",
                        severity=IssueSeverity.BLOCKING,
                        column=col,
                        message=f"Column '{col}' contains {inf_cnt} infinite values.",
                        details={"count": inf_cnt},
                    )
                )

        # Probability bounds check [0, 1]
        invalid_probability_count = 0
        if (
            contract.probability_column
            and contract.probability_column in parsed_numerics
            and contract.monitoring_mode
            in (MonitoringMode.FEATURES_AND_PREDICTIONS, MonitoringMode.FULL)
        ):
            prob_series = parsed_numerics[contract.probability_column].dropna()
            finite_probs = prob_series[~np.isinf(prob_series)]
            out_of_range = int(((finite_probs < 0.0) | (finite_probs > 1.0)).sum())
            conv_fail_prob = numerical_conversion_failures.get(contract.probability_column, 0)
            inf_prob = infinite_values.get(contract.probability_column, 0)
            invalid_probability_count = out_of_range + conv_fail_prob + inf_prob
            if out_of_range > 0:
                blocking_errors.append(
                    ValidationIssue(
                        code="INVALID_PROBABILITIES",
                        severity=IssueSeverity.BLOCKING,
                        column=contract.probability_column,
                        message=(
                            f"Probability column '{contract.probability_column}' has "
                            f"{out_of_range} values outside [0, 1]."
                        ),
                        details={"out_of_range_count": out_of_range},
                    )
                )

        # Prediction label validation
        invalid_prediction_label_count = 0
        if (
            contract.prediction_column
            and contract.prediction_column in df.columns
            and contract.monitoring_mode
            in (MonitoringMode.FEATURES_AND_PREDICTIONS, MonitoringMode.FULL)
        ):
            invalid_prediction_label_count = _count_invalid_labels(
                df[contract.prediction_column], contract.valid_labels
            )
            if invalid_prediction_label_count > 0:
                blocking_errors.append(
                    ValidationIssue(
                        code="INVALID_PREDICTION_LABELS",
                        severity=IssueSeverity.BLOCKING,
                        column=contract.prediction_column,
                        message=(
                            f"Prediction column '{contract.prediction_column}' has "
                            f"{invalid_prediction_label_count} invalid labels outside "
                            f"{list(contract.valid_labels)}."
                        ),
                        details={"count": invalid_prediction_label_count},
                    )
                )

        # Ground-truth label coverage & validation (missing ground truth is supported!)
        invalid_ground_truth_label_count = 0
        ground_truth_coverage_count: int | None = None
        ground_truth_coverage_pct: float | None = None

        if contract.ground_truth_column:
            if contract.ground_truth_column in df.columns:
                non_null_gt = int(df[contract.ground_truth_column].notna().sum())
                ground_truth_coverage_count = non_null_gt
                ground_truth_coverage_pct = (
                    round((non_null_gt / row_count) * 100.0, 4) if row_count > 0 else 0.0
                )

                if non_null_gt == 0 and row_count > 0:
                    warnings.append(
                        ValidationIssue(
                            code="MISSING_GROUND_TRUTH_LABELS",
                            severity=IssueSeverity.WARNING,
                            column=contract.ground_truth_column,
                            message=(
                                f"Ground-truth column '{contract.ground_truth_column}' "
                                "is completely unlabeled (0% coverage)."
                            ),
                            details={"coverage_pct": 0.0},
                        )
                    )
                elif 0 < non_null_gt < row_count:
                    warnings.append(
                        ValidationIssue(
                            code="PARTIAL_GROUND_TRUTH_COVERAGE",
                            severity=IssueSeverity.WARNING,
                            column=contract.ground_truth_column,
                            message=(
                                f"Ground-truth column '{contract.ground_truth_column}' "
                                f"has partial coverage ({ground_truth_coverage_pct:.2f}%)."
                            ),
                            details={
                                "coverage_count": non_null_gt,
                                "coverage_pct": ground_truth_coverage_pct,
                            },
                        )
                    )

                invalid_ground_truth_label_count = _count_invalid_labels(
                    df[contract.ground_truth_column], contract.valid_labels
                )
                if invalid_ground_truth_label_count > 0:
                    blocking_errors.append(
                        ValidationIssue(
                            code="INVALID_GROUND_TRUTH_LABELS",
                            severity=IssueSeverity.BLOCKING,
                            column=contract.ground_truth_column,
                            message=(
                                f"Ground-truth column '{contract.ground_truth_column}' has "
                                f"{invalid_ground_truth_label_count} invalid labels outside "
                                f"{list(contract.valid_labels)}."
                            ),
                            details={"count": invalid_ground_truth_label_count},
                        )
                    )
            else:
                ground_truth_coverage_count = 0
                ground_truth_coverage_pct = 0.0
                warnings.append(
                    ValidationIssue(
                        code="GROUND_TRUTH_COLUMN_ABSENT",
                        severity=IssueSeverity.WARNING,
                        column=contract.ground_truth_column,
                        message=(
                            f"Configured ground-truth column '{contract.ground_truth_column}' "
                            "is not present in this dataset (treated as unlabeled)."
                        ),
                    )
                )

        # Reference vs current schema compatibility & unexpected categorical values
        unexpected_categorical_values: dict[str, list[str]] = {}
        schema_mismatches: list[str] = []
        schema_compatible = True

        if reference_df is not None:
            for col in contract.feature_columns:
                if col not in reference_df.columns:
                    schema_mismatches.append(f"Feature '{col}' is missing from reference dataset.")
                if col not in df.columns:
                    schema_mismatches.append(
                        f"Feature '{col}' is missing from {dataset_role} dataset."
                    )

            if row_count > 0 and len(reference_df) > 0:
                for col in contract.numerical_features:
                    if col in reference_df.columns and col in df.columns:
                        ref_is_num = pd.api.types.is_numeric_dtype(reference_df[col])
                        cur_is_num = pd.api.types.is_numeric_dtype(df[col])
                        if ref_is_num and not cur_is_num:
                            schema_mismatches.append(
                                f"Numerical feature '{col}' has non-numeric dtype "
                                f"'{df[col].dtype}' in {dataset_role} dataset "
                                f"(reference is '{reference_df[col].dtype}')."
                            )
                        elif not ref_is_num and cur_is_num:
                            schema_mismatches.append(
                                f"Numerical feature '{col}' has non-numeric dtype "
                                f"'{reference_df[col].dtype}' in reference dataset."
                            )

            if schema_mismatches:
                schema_compatible = False
                blocking_errors.append(
                    ValidationIssue(
                        code="SCHEMA_MISMATCH",
                        severity=IssueSeverity.BLOCKING,
                        message="Feature schema mismatch between reference and current datasets.",
                        details={"mismatches": schema_mismatches},
                    )
                )

            for col in contract.categorical_features:
                if col in reference_df.columns and col in df.columns:
                    ref_cats = set(reference_df[col].dropna().astype(str).unique())
                    cur_cats = set(df[col].dropna().astype(str).unique())
                    unseen = sorted(cur_cats - ref_cats)
                    if unseen:
                        unexpected_categorical_values[col] = unseen
                        warnings.append(
                            ValidationIssue(
                                code="UNEXPECTED_CATEGORICAL_VALUES",
                                severity=IssueSeverity.WARNING,
                                column=col,
                                message=(
                                    f"Categorical feature '{col}' contains {len(unseen)} "
                                    f"unseen value(s): {unseen}"
                                ),
                                details={"unexpected_values": unseen},
                            )
                        )

        is_valid = len(blocking_errors) == 0

        report = DataQualityReport(
            dataset_role=dataset_role,
            is_valid=is_valid,
            row_count=row_count,
            column_count=column_count,
            column_names=column_names,
            detected_types=detected_types,
            missing_values=missing_values,
            missing_value_percentages=missing_value_percentages,
            duplicate_row_count=duplicate_row_count,
            duplicate_record_id_count=duplicate_record_id_count,
            constant_columns=constant_columns,
            infinite_values=infinite_values,
            numerical_conversion_failures=numerical_conversion_failures,
            invalid_probability_count=invalid_probability_count,
            invalid_prediction_label_count=invalid_prediction_label_count,
            invalid_ground_truth_label_count=invalid_ground_truth_label_count,
            unexpected_categorical_values=unexpected_categorical_values,
            missing_columns=missing_columns,
            additional_columns=additional_columns,
            schema_compatible=schema_compatible,
            schema_mismatches=schema_mismatches,
            ground_truth_coverage_count=ground_truth_coverage_count,
            ground_truth_coverage_pct=ground_truth_coverage_pct,
            blocking_errors=blocking_errors,
            warnings=warnings,
        )

        logger.info(
            "Completed data quality evaluation",
            extra={
                "context": {
                    "dataset_role": dataset_role,
                    "is_valid": is_valid,
                    "row_count": row_count,
                    "blocking_errors": len(blocking_errors),
                    "warnings": len(warnings),
                }
            },
        )
        return report
