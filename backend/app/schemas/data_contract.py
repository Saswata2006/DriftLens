"""Model-agnostic data contract schemas for DriftLens.

Defines the configurable column mapping, monitoring modes, and validation
constraints for tabular binary classification datasets.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

LabelValue = int | float | str


class MonitoringMode(StrEnum):
    """Supported monitoring modes for DriftLens."""

    FEATURES_ONLY = "features_only"
    FEATURES_AND_PREDICTIONS = "features_and_predictions"
    FULL = "full"


class DataContract(BaseModel):
    """Model-agnostic data contract for tabular binary classification monitoring.

    Notes on binary classification semantics:
        - ``probability_column`` represents the predicted probability of the
          configured ``positive_label`` (not necessarily class ``1``).
        - DriftLens does NOT assume that ``prediction_column`` values were
          produced using a ``0.5`` decision threshold on ``probability_column``.
        - Metadata columns (ID, timestamp, probability, prediction, ground truth)
          are strictly excluded from feature columns by default.
        - Numerical columns are NOT automatically inferred as model features;
          features must be explicitly declared in ``numerical_features`` or
          ``categorical_features``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    task_type: Literal["binary_classification"] = "binary_classification"
    monitoring_mode: MonitoringMode = MonitoringMode.FULL

    record_id_column: str | None = Field(
        default=None,
        description="Optional unique record identifier column (excluded from features).",
    )
    numerical_features: list[str] = Field(
        default_factory=list,
        description="Explicit list of numerical feature column names.",
    )
    categorical_features: list[str] = Field(
        default_factory=list,
        description="Explicit list of categorical feature column names.",
    )
    probability_column: str | None = Field(
        default=None,
        description=(
            "Column containing predicted probabilities for the configured positive_label."
        ),
    )
    prediction_column: str | None = Field(
        default=None,
        description=(
            "Column containing predicted class labels. No 0.5 threshold assumption is made."
        ),
    )
    ground_truth_column: str | None = Field(
        default=None,
        description="Optional column containing delayed or partial ground-truth labels.",
    )
    timestamp_column: str | None = Field(
        default=None,
        description="Optional event or inference timestamp column (excluded from features).",
    )
    positive_label: LabelValue = Field(
        default=1,
        description="Label value representing the positive class.",
    )
    negative_label: LabelValue = Field(
        default=0,
        description="Label value representing the negative class.",
    )

    @model_validator(mode="after")
    def _validate_contract_consistency(self) -> DataContract:
        if not self.numerical_features and not self.categorical_features:
            raise ValueError(
                "At least one feature must be configured in "
                "`numerical_features` or `categorical_features`."
            )

        if self.positive_label == self.negative_label and type(self.positive_label) is type(
            self.negative_label
        ):
            raise ValueError("`positive_label` and `negative_label` must be distinct.")

        # Check for duplicates within feature lists
        if len(set(self.numerical_features)) != len(self.numerical_features):
            raise ValueError("`numerical_features` contains duplicate column names.")
        if len(set(self.categorical_features)) != len(self.categorical_features):
            raise ValueError("`categorical_features` contains duplicate column names.")

        # Check overlap between numerical and categorical features
        feature_overlap = set(self.numerical_features) & set(self.categorical_features)
        if feature_overlap:
            raise ValueError(
                f"Columns cannot be both numerical and categorical: {sorted(feature_overlap)}"
            )

        # Ensure metadata columns are excluded from feature columns
        metadata_cols = {
            name: col
            for name, col in {
                "record_id_column": self.record_id_column,
                "probability_column": self.probability_column,
                "prediction_column": self.prediction_column,
                "ground_truth_column": self.ground_truth_column,
                "timestamp_column": self.timestamp_column,
            }.items()
            if col is not None
        }

        all_features = set(self.numerical_features) | set(self.categorical_features)
        for role, col in metadata_cols.items():
            if col in all_features:
                raise ValueError(
                    f"Metadata column '{col}' ({role}) must be excluded from feature columns."
                )

        # Ensure distinct metadata column names where multiple are configured
        seen_meta: dict[str, str] = {}
        for role, col in metadata_cols.items():
            if col in seen_meta:
                raise ValueError(
                    f"Column '{col}' is assigned to multiple metadata roles: "
                    f"{seen_meta[col]} and {role}."
                )
            seen_meta[col] = role

        # Validate mode-specific requirements
        if self.monitoring_mode == MonitoringMode.FEATURES_AND_PREDICTIONS and (
            not self.probability_column or not self.prediction_column
        ):
            raise ValueError(
                "Monitoring mode 'features_and_predictions' requires both "
                "`probability_column` and `prediction_column`."
            )
        if self.monitoring_mode == MonitoringMode.FULL and (
            not self.probability_column
            or not self.prediction_column
            or not self.ground_truth_column
        ):
            raise ValueError(
                "Monitoring mode 'full' requires `probability_column`, "
                "`prediction_column`, and `ground_truth_column`."
            )

        return self

    @property
    def feature_columns(self) -> list[str]:
        """Return all configured model feature columns in deterministic order."""
        return [*self.numerical_features, *self.categorical_features]

    @property
    def valid_labels(self) -> tuple[LabelValue, LabelValue]:
        """Return the configured ``(negative_label, positive_label)`` pair."""
        return (self.negative_label, self.positive_label)

    def required_columns(self, include_ground_truth: bool = True) -> list[str]:
        """Return columns required by the contract for the active monitoring mode.

        Args:
            include_ground_truth: When False (e.g., unlabeled production batches),
                ``ground_truth_column`` is not treated as strictly required even
                if configured.
        """
        cols: list[str] = [*self.feature_columns]
        if self.record_id_column:
            cols.append(self.record_id_column)
        if self.timestamp_column:
            cols.append(self.timestamp_column)

        if self.monitoring_mode in (
            MonitoringMode.FEATURES_AND_PREDICTIONS,
            MonitoringMode.FULL,
        ):
            if self.probability_column:
                cols.append(self.probability_column)
            if self.prediction_column:
                cols.append(self.prediction_column)

        if (
            self.monitoring_mode == MonitoringMode.FULL
            and include_ground_truth
            and self.ground_truth_column
        ):
            cols.append(self.ground_truth_column)

        return cols
