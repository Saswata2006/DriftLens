"""Command-line runner for DriftLens unified Days 1-4 monitoring."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from backend.app.core.exceptions import DriftLensError
from backend.app.schemas.alerts import AlertConfig, OverallMonitoringStatus
from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.drift import DriftConfig
from backend.app.schemas.monitoring import DegradationStatus, MonitoringConfig
from backend.app.schemas.report import UnifiedMonitoringReport
from backend.app.schemas.slices import SliceConfig, SliceDefinition
from backend.app.services.ingestion import load_reference_and_current
from backend.engines.orchestration import UnifiedMonitor
from ml.drift_simulator import get_loan_default_contract
from pydantic import ValidationError


def _load_json_model[T](path: Path, model_cls: type[T]) -> T:
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: '{path}'")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return model_cls.model_validate(raw)  # type: ignore[attr-defined, no-any-return]


def _format_summary(report: UnifiedMonitoringReport) -> str:
    mm = report.model_monitoring
    lines = [
        "=== DriftLens Unified Monitoring Report ===",
        f"Overall Status      : {report.overall_status.value}",
        f"Validation Passed   : {mm.validation_passed}",
        f"Status Reasons      : {'; '.join(report.status_reasons)}",
    ]

    if report.input_drift is not None:
        id_rep = report.input_drift
        lines.append(
            f"Input Drift         : {id_rep.dataset_status.value} "
            f"({id_rep.drifted_features}/{id_rep.evaluated_features} drifted)"
        )
    else:
        lines.append("Input Drift         : blocked_by_quality")

    if mm.prediction_drift is not None:
        lines.append(
            f"Output Drift        : pred={mm.prediction_drift.drift_detected}, "
            f"prob={mm.probability_drift.drift_detected if mm.probability_drift else None}, "
            f"conf={mm.confidence_drift.drift_detected if mm.confidence_drift else None}"
        )

    if mm.performance_comparison and mm.performance_comparison.comparisons:
        degraded = [
            c.metric_name
            for c in mm.performance_comparison.comparisons
            if c.degradation_status == DegradationStatus.DEGRADED
        ]
        lines.append(f"Degraded Metrics    : {degraded if degraded else 'None'}")

    if mm.current_silent_failures is not None:
        sf = mm.current_silent_failures
        lines.append(
            f"Confirmed Failures  : {sf.high_confidence_incorrect_count} "
            f"(hc_error_rate={sf.high_confidence_error_rate})"
        )

    if report.slice_analysis and report.slice_analysis.ranked_slices:
        lines.append("Worst Supported Slices:")
        for rs in report.slice_analysis.ranked_slices[:5]:
            lines.append(f"  #{rs.rank} {rs.slice_name}: {rs.reason}")

    lines.append(
        f"Alerts              : total={report.alert_summary.total_alerts} "
        f"{report.alert_summary.counts_by_severity}"
    )
    for alert in report.alert_summary.alerts[:6]:
        lines.append(
            f"  [{alert.severity.value.upper()}] {alert.affected_entity}: {alert.evidence_summary}"
        )

    if report.recommendations:
        lines.append("Recommendations:")
        for rec in report.recommendations[:5]:
            lines.append(f"  - [{rec.priority.value.upper()}] {rec.title}")

    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run DriftLens unified monitoring pipeline.")
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--contract", type=Path, default=None)
    parser.add_argument("--drift-config", type=Path, default=None)
    parser.add_argument("--monitoring-config", type=Path, default=None)
    parser.add_argument("--slice-config", type=Path, default=None)
    parser.add_argument("--alert-config", type=Path, default=None)
    parser.add_argument("--user-slices", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        contract = (
            _load_json_model(args.contract, DataContract)
            if args.contract is not None
            else get_loan_default_contract()
        )
        d_cfg = (
            _load_json_model(args.drift_config, DriftConfig)
            if args.drift_config is not None
            else DriftConfig()
        )
        m_cfg = (
            _load_json_model(args.monitoring_config, MonitoringConfig)
            if args.monitoring_config is not None
            else MonitoringConfig()
        )
        s_cfg = (
            _load_json_model(args.slice_config, SliceConfig)
            if args.slice_config is not None
            else SliceConfig()
        )
        a_cfg = (
            _load_json_model(args.alert_config, AlertConfig)
            if args.alert_config is not None
            else AlertConfig()
        )
        user_slices: list[SliceDefinition] | None = None
        if args.user_slices is not None:
            raw_list = json.loads(args.user_slices.read_text(encoding="utf-8"))
            user_slices = [SliceDefinition.model_validate(item) for item in raw_list]

        ref_df, cur_df = load_reference_and_current(
            args.reference, args.current, contract, current_include_ground_truth=False
        )
        report = UnifiedMonitor().run(
            ref_df,
            cur_df,
            contract,
            drift_config=d_cfg,
            monitoring_config=m_cfg,
            slice_config=s_cfg,
            alert_config=a_cfg,
            user_slices=user_slices,
        )
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(report.to_json_dict(), indent=2) + "\n", encoding="utf-8"
            )

        print(_format_summary(report))
        return 2 if report.overall_status == OverallMonitoringStatus.INVALID_INPUT else 0
    except (
        DriftLensError,
        FileNotFoundError,
        ValidationError,
        json.JSONDecodeError,
        ValueError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
