"""Tests for evidence-based corrective recommendations."""

from __future__ import annotations

from backend.app.schemas.alerts import AlertSummary
from backend.app.schemas.data_contract import MonitoringMode
from backend.app.schemas.drift import DatasetDriftReport, DriftConfig, DriftStatus
from backend.app.schemas.monitoring import (
    DegradationStatus,
    MetricComparison,
    MetricStatus,
    ModelMonitoringReport,
    MonitoringCapability,
    MonitoringConfig,
    PerformanceComparisonSummary,
)
from backend.app.schemas.quality import DataQualityReport
from backend.engines.alerts import RecommendationEngine


def _q(valid: bool = True) -> DataQualityReport:
    return DataQualityReport(
        dataset_role="current",
        is_valid=valid,
        row_count=100,
        column_count=2,
        column_names=["x", "y"],
        detected_types={"x": "float64", "y": "int64"},
        missing_values={},
        missing_value_percentages={},
        duplicate_row_count=0,
    )


def test_recommendations_for_degradation_without_drift() -> None:
    q = _q(True)
    drift = DatasetDriftReport(
        total_features=1,
        evaluated_features=1,
        drifted_features=0,
        stable_features=1,
        moderate_drift_count=0,
        significant_drift_count=0,
        insufficient_data_count=0,
        unavailable_features=0,
        drift_share=0.0,
        evaluation_coverage=1.0,
        dataset_status=DriftStatus.STABLE,
        reference_quality_valid=True,
        current_quality_valid=True,
        config=DriftConfig(),
    )
    mm = ModelMonitoringReport(
        validation_passed=True,
        capability=MonitoringCapability(
            mode=MonitoringMode.FULL,
            can_monitor_features=True,
            can_monitor_predictions=True,
            can_monitor_probabilities=True,
            can_monitor_confidence=True,
            reference_labeled=True,
            current_labeled=True,
            can_evaluate_reference_performance=True,
            can_evaluate_current_performance=True,
            can_compare_performance=True,
        ),
        performance_comparison=PerformanceComparisonSummary(
            status=MetricStatus.AVAILABLE,
            reference_eligible_count=100,
            current_eligible_count=100,
            reference_coverage_pct=100.0,
            current_coverage_pct=100.0,
            comparisons=[
                MetricComparison(
                    metric_name="accuracy",
                    reference_value=0.90,
                    current_value=0.70,
                    absolute_change=-0.20,
                    relative_change=-0.222,
                    expected_direction="higher_is_better",
                    degradation_status=DegradationStatus.DEGRADED,
                    tolerance=0.03,
                )
            ],
        ),
        config=MonitoringConfig(),
    )
    recs = RecommendationEngine().generate(
        ref_quality=q,
        cur_quality=q,
        input_drift=drift,
        model_monitoring=mm,
        slice_analysis=None,
        alert_summary=AlertSummary(total_alerts=0, counts_by_severity={}),
    )
    rec_ids = {r.recommendation_id for r in recs}
    assert "rec_degradation_without_drift" in rec_ids
