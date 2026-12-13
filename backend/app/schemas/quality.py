"""Structured data quality report schemas for DriftLens."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class IssueSeverity(StrEnum):
    """Severity classification for data quality findings."""

    BLOCKING = "blocking"
    WARNING = "warning"


class ValidationIssue(BaseModel):
    """Individual blocking error or non-blocking quality warning."""

    model_config = ConfigDict(extra="forbid")

    code: str
    severity: IssueSeverity
    message: str
    column: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class DataQualityReport(BaseModel):
    """JSON-serializable data quality and schema validation report."""

    model_config = ConfigDict(extra="forbid")

    dataset_role: str = Field(
        default="current",
        description="Role of the evaluated dataset (e.g., 'reference' or 'current').",
    )
    is_valid: bool = Field(description="True when no blocking validation errors were detected.")
    row_count: int
    column_count: int
    column_names: list[str]
    detected_types: dict[str, str]

    missing_values: dict[str, int]
    missing_value_percentages: dict[str, float]

    duplicate_row_count: int
    duplicate_record_id_count: int | None = None

    constant_columns: list[str] = Field(default_factory=list)
    infinite_values: dict[str, int] = Field(default_factory=dict)
    numerical_conversion_failures: dict[str, int] = Field(default_factory=dict)

    invalid_probability_count: int = 0
    invalid_prediction_label_count: int = 0
    invalid_ground_truth_label_count: int = 0

    unexpected_categorical_values: dict[str, list[str]] = Field(default_factory=dict)

    missing_columns: list[str] = Field(default_factory=list)
    additional_columns: list[str] = Field(default_factory=list)
    schema_compatible: bool = True
    schema_mismatches: list[str] = Field(default_factory=list)

    ground_truth_coverage_count: int | None = None
    ground_truth_coverage_pct: float | None = None

    blocking_errors: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[ValidationIssue] = Field(default_factory=list)

    def to_json_dict(self) -> dict[str, Any]:
        """Serialize the report to a pure JSON-compatible dictionary."""
        return self.model_dump(mode="json")
