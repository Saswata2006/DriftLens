"""Unified Day 4 monitoring orchestration across quality, drift, monitoring, slices, and alerts."""

from __future__ import annotations

import time
from typing import Any

import pandas as pd

from backend.app.core.logging import get_logger
from backend.app.schemas.alerts import AlertConfig
from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.drift import DatasetDriftReport, DriftConfig
from backend.app.schemas.monitoring import MonitoringConfig
from backend.app.schemas.report import UnifiedMonitoringReport
from backend.app.schemas.slices import (
    SliceAnalysisReport,
    SliceConfig,
    SliceDefinition,
    SliceRankingCriterion,
)
from backend.engines.alerts import AlertEngine, RecommendationEngine, determine_overall_status
from backend.engines.data_quality import DataQualityEngine
from backend.engines.drift import DriftDetector
from backend.engines.monitoring import ModelMonitor
from backend.engines.slicing import SliceDebugger

logger = get_logger(__name__)


class UnifiedMonitor:
    """End-to-end orchestrator for DriftLens Days 1–4 monitoring engines."""

    def __init__(self) -> None:
        self._quality_engine = DataQualityEngine()
        self._drift_detector = DriftDetector(quality_engine=self._quality_engine)
        self._model_monitor = ModelMonitor(quality_engine=self._quality_engine)
        self._slice_debugger = SliceDebugger()
        self._alert_engine = AlertEngine()
        self._rec_engine = RecommendationEngine()

    def run(
        self,
        reference_df: pd.DataFrame,
        current_df: pd.DataFrame,
        contract: DataContract,
        *,
        drift_config: DriftConfig | None = None,
        monitoring_config: MonitoringConfig | None = None,
        slice_config: SliceConfig | None = None,
        alert_config: AlertConfig | None = None,
        user_slices: list[SliceDefinition] | None = None,
        ranking_criterion: SliceRankingCriterion | None = None,
        include_runtime_metadata: bool = False,
    ) -> UnifiedMonitoringReport:
        """Execute full monitoring pipeline deterministically on reference and current data."""
        t0 = time.perf_counter()
        d_cfg = drift_config or DriftConfig()
        m_cfg = monitoring_config or MonitoringConfig()
        s_cfg = slice_config or SliceConfig()
        a_cfg = alert_config or AlertConfig()

        ref_quality = self._quality_engine.evaluate(
            reference_df, contract, dataset_role="reference"
        )
        cur_quality = self._quality_engine.evaluate(
            current_df, contract, reference_df=reference_df, dataset_role="current"
        )
        validation_passed = ref_quality.is_valid and cur_quality.is_valid

        input_drift: DatasetDriftReport | None = None
        if validation_passed:
            input_drift = self._drift_detector.detect(
                reference_df, current_df, contract, config=d_cfg
            )

        model_monitoring = self._model_monitor.evaluate(
            reference_df, current_df, contract, config=m_cfg
        )

        slice_analysis: SliceAnalysisReport | None = None
        if model_monitoring.capability.can_monitor_predictions:
            slice_analysis = self._slice_debugger.analyze(
                reference_df,
                current_df,
                contract,
                slice_config=s_cfg,
                monitoring_config=m_cfg,
                drift_config=d_cfg,
                user_slices=user_slices,
                ranking_criterion=ranking_criterion,
                validation_passed=validation_passed,
            )

        alert_summary = self._alert_engine.evaluate(
            ref_quality=ref_quality,
            cur_quality=cur_quality,
            input_drift=input_drift,
            model_monitoring=model_monitoring,
            slice_analysis=slice_analysis,
            slice_config=s_cfg,
            alert_config=a_cfg,
        )

        recommendations = self._rec_engine.generate(
            ref_quality=ref_quality,
            cur_quality=cur_quality,
            input_drift=input_drift,
            model_monitoring=model_monitoring,
            slice_analysis=slice_analysis,
            alert_summary=alert_summary,
        )

        overall_status, status_reasons = determine_overall_status(
            ref_quality=ref_quality,
            cur_quality=cur_quality,
            input_drift=input_drift,
            model_monitoring=model_monitoring,
            alerts=alert_summary.alerts,
            alert_config=a_cfg,
            full_counts_by_severity=alert_summary.counts_by_severity,
        )

        analytical_availability = {
            "data_quality": "available",
            "input_drift": "available" if input_drift is not None else "blocked_by_quality",
            **{k: v.value for k, v in model_monitoring.metric_availability.items()},
            "slice_analysis": (
                "available"
                if (slice_analysis and slice_analysis.validation_passed)
                else "unavailable"
            ),
        }

        runtime_metadata: dict[str, Any] = {}
        if include_runtime_metadata:
            runtime_metadata["elapsed_seconds"] = round(time.perf_counter() - t0, 4)

        limitations = [
            "Exploratory slice associations are not causal root-cause proof "
            "or fairness certification.",
            "Data drift and performance degradation do not automatically justify retraining.",
            "All default thresholds are configurable heuristics.",
        ]

        logger.info(
            "Completed unified monitoring run",
            extra={
                "context": {
                    "overall_status": overall_status.value,
                    "total_alerts": alert_summary.total_alerts,
                    "recommendations": len(recommendations),
                }
            },
        )
        return UnifiedMonitoringReport(
            overall_status=overall_status,
            status_reasons=status_reasons,
            analytical_availability=analytical_availability,
            data_contract=contract,
            reference_quality=ref_quality,
            current_quality=cur_quality,
            input_drift=input_drift,
            model_monitoring=model_monitoring,
            slice_analysis=slice_analysis,
            alert_summary=alert_summary,
            recommendations=recommendations,
            drift_config=d_cfg,
            monitoring_config=m_cfg,
            slice_config=s_cfg,
            alert_config=a_cfg,
            limitations=limitations,
            runtime_metadata=runtime_metadata,
        )
