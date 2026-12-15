"""Slice debugging analyzer orchestrating discovery, evaluation, and ranking."""

from __future__ import annotations

import pandas as pd

from backend.app.core.logging import get_logger
from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.drift import DriftConfig
from backend.app.schemas.monitoring import MonitoringConfig
from backend.app.schemas.slices import (
    SliceAnalysisReport,
    SliceConfig,
    SliceDefinition,
    SliceEvaluationResult,
    SliceRankingCriterion,
    SliceSupportStatus,
)
from backend.engines.monitoring.performance import evaluate_performance
from backend.engines.slicing.discovery import discover_slices
from backend.engines.slicing.evaluator import evaluate_slice
from backend.engines.slicing.ranking import rank_slices

logger = get_logger(__name__)


class SliceDebugger:
    """Orchestrates automatic/user slice discovery, evaluation, and deterministic ranking."""

    def analyze(
        self,
        reference_df: pd.DataFrame,
        current_df: pd.DataFrame,
        contract: DataContract,
        *,
        slice_config: SliceConfig | None = None,
        monitoring_config: MonitoringConfig | None = None,
        drift_config: DriftConfig | None = None,
        user_slices: list[SliceDefinition] | None = None,
        ranking_criterion: SliceRankingCriterion | None = None,
        validation_passed: bool = True,
    ) -> SliceAnalysisReport:
        """Run slice discovery, evaluation, and ranking on reference and current DataFrames."""
        s_cfg = slice_config or SliceConfig()
        m_cfg = monitoring_config or MonitoringConfig()
        d_cfg = drift_config or DriftConfig()
        active_criterion = ranking_criterion or s_cfg.ranking_criterion

        if not validation_passed:
            return SliceAnalysisReport(
                validation_passed=False,
                total_discovered_slices=0,
                evaluated_slices_count=0,
                supported_slices_count=0,
                insufficient_support_count=0,
                ranking_criterion=active_criterion,
                warnings=[
                    "Slice analysis skipped because blocking data quality validation errors exist."
                ],
                limitations=[
                    "Invalid inputs must be resolved before slice-level metrics can be trusted."
                ],
                config=s_cfg,
            )

        discovered, skipped = discover_slices(
            reference_df,
            current_df,
            contract,
            s_cfg,
            user_slices=user_slices,
        )

        # Compute both overall baselines once. Reference gaps distinguish a persistent
        # weak segment from a newly widened segment gap.
        overall_ref_perf, _ = evaluate_performance(reference_df, contract, m_cfg)
        overall_cur_perf, overall_cur_cm = evaluate_performance(current_df, contract, m_cfg)
        overall_acc = overall_cur_perf.accuracy
        overall_f1 = overall_cur_perf.f1_score
        total_cur_errors = (
            (overall_cur_cm.fp + overall_cur_cm.fn) if overall_cur_cm is not None else None
        )

        evaluations: list[SliceEvaluationResult] = []
        within_drift_budget = (
            s_cfg.max_within_slice_drift_analyses if s_cfg.enable_within_slice_drift else 0
        )
        within_drift_used = 0

        for slice_def in discovered:
            run_drift = within_drift_used < within_drift_budget
            ev = evaluate_slice(
                slice_def,
                reference_df,
                current_df,
                contract,
                s_cfg,
                m_cfg,
                overall_cur_accuracy=overall_acc,
                overall_ref_accuracy=overall_ref_perf.accuracy,
                overall_cur_f1=overall_f1,
                total_cur_errors=total_cur_errors,
                overall_cur_labeled_records=overall_cur_perf.eligible_count,
                run_within_slice_drift=run_drift,
                drift_config=d_cfg,
            )
            if ev.within_slice_drift_summary is not None:
                within_drift_used += 1
            evaluations.append(ev)

        ranked = rank_slices(evaluations, s_cfg, criterion=active_criterion)
        supported_count = sum(
            1 for ev in evaluations if ev.support_status == SliceSupportStatus.SUPPORTED
        )
        insufficient_count = len(evaluations) - supported_count

        warnings: list[str] = []
        if supported_count == 0 and len(evaluations) > 0:
            warnings.append("No slices met minimum support requirements; ranked_slices is empty.")

        logger.info(
            "Completed slice analysis",
            extra={
                "context": {
                    "evaluated_slices": len(evaluations),
                    "supported_slices": supported_count,
                    "ranked_slices": len(ranked),
                }
            },
        )
        return SliceAnalysisReport(
            validation_passed=True,
            total_discovered_slices=len(discovered) + len(skipped),
            evaluated_slices_count=len(evaluations),
            supported_slices_count=supported_count,
            insufficient_support_count=insufficient_count,
            ranking_criterion=active_criterion,
            ranked_slices=ranked,
            all_evaluations=evaluations,
            skipped_slices=skipped,
            warnings=warnings,
            limitations=[
                "Exploratory slice ranking is not causal root-cause proof "
                "or fairness certification.",
                "Overlapping slices share records; error contribution shares do not sum to 100%.",
            ],
            config=s_cfg,
        )
