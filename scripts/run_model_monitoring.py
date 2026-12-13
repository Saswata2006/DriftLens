"""Command-line runner for DriftLens Day 3 model performance and calibration monitoring."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from backend.app.core.exceptions import DriftLensError
from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.monitoring import ModelMonitoringReport, MonitoringConfig
from backend.app.services.ingestion import load_reference_and_current
from backend.engines.monitoring import ModelMonitor
from ml.drift_simulator import get_loan_default_contract
from pydantic import ValidationError


def _load_json_model[T](path: Path, model_cls: type[T]) -> T:
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: '{path}'")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return model_cls.model_validate(raw)  # type: ignore[attr-defined, no-any-return]


def _fmt_metric(val: float | None, fmt: str = ".4f") -> str:
    return f"{val:{fmt}}" if val is not None else "N/A"


def _format_terminal_summary(report: ModelMonitoringReport) -> str:
    cap = report.capability
    lines = [
        "=== DriftLens Model Monitoring Report ===",
        f"Validation Passed   : {report.validation_passed}",
        (
            f"Monitoring Mode     : {cap.mode.value} "
            f"(outputs={cap.can_monitor_predictions}, "
            f"ref_labeled={cap.reference_labeled}, cur_labeled={cap.current_labeled})"
        ),
        (
            f"Label Coverage      : "
            f"ref={_fmt_metric(report.reference_label_coverage_pct, '.1f')}%, "
            f"cur={_fmt_metric(report.current_label_coverage_pct, '.1f')}%"
        ),
    ]

    if not report.validation_passed:
        lines.append("")
        lines.append("Blocking Validation Errors:")
        for err in report.blocking_errors:
            lines.append(f"  - {err}")
        return "\n".join(lines)

    if report.reference_performance and report.current_performance:
        rp = report.reference_performance
        cp = report.current_performance
        lines.extend(
            [
                "",
                f"{'Metric':<20} {'Reference':>12} {'Current':>12}",
                "-" * 46,
                f"{'accuracy':<20} {_fmt_metric(rp.accuracy):>12} {_fmt_metric(cp.accuracy):>12}",
                f"{'f1_score':<20} {_fmt_metric(rp.f1_score):>12} {_fmt_metric(cp.f1_score):>12}",
                f"{'roc_auc':<20} {_fmt_metric(rp.roc_auc):>12} {_fmt_metric(cp.roc_auc):>12}",
                f"{'brier_score':<20} {_fmt_metric(rp.brier_score):>12} "
                f"{_fmt_metric(cp.brier_score):>12}",
                f"{'log_loss':<20} {_fmt_metric(rp.log_loss):>12} {_fmt_metric(cp.log_loss):>12}",
            ]
        )

    if report.reference_calibration and report.current_calibration:
        rc = report.reference_calibration
        cc = report.current_calibration
        lines.extend(
            [
                f"{'ece':<20} {_fmt_metric(rc.ece):>12} {_fmt_metric(cc.ece):>12}",
                f"{'mce':<20} {_fmt_metric(rc.mce):>12} {_fmt_metric(cc.mce):>12}",
            ]
        )

    if report.current_silent_failures:
        sf = report.current_silent_failures
        lines.extend(
            [
                "",
                (
                    f"Silent Failures     : count={sf.high_confidence_incorrect_count}, "
                    f"hc_error_rate={_fmt_metric(sf.high_confidence_error_rate)}, "
                    f"threshold={sf.confidence_threshold:.2f} (status={sf.status.value})"
                ),
            ]
        )

    if report.performance_comparison and report.performance_comparison.comparisons:
        degraded = [
            c.metric_name
            for c in report.performance_comparison.comparisons
            if c.degradation_status.value == "degraded"
        ]
        lines.append(f"Degraded Metrics    : {degraded if degraded else 'None'}")

    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run DriftLens Day 3 model performance and calibration monitoring."
    )
    parser.add_argument("--reference", type=Path, required=True, help="Reference CSV path.")
    parser.add_argument("--current", type=Path, required=True, help="Current CSV path.")
    parser.add_argument(
        "--contract",
        type=Path,
        default=None,
        help="Optional DataContract JSON path. Defaults to demo loan-default contract.",
    )
    parser.add_argument(
        "--monitoring-config",
        type=Path,
        default=None,
        help="Optional MonitoringConfig JSON path.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional output JSON report path.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        contract = (
            _load_json_model(args.contract, DataContract)
            if args.contract is not None
            else get_loan_default_contract()
        )
        config = (
            _load_json_model(args.monitoring_config, MonitoringConfig)
            if args.monitoring_config is not None
            else MonitoringConfig()
        )
        ref_df, cur_df = load_reference_and_current(
            args.reference,
            args.current,
            contract,
            current_include_ground_truth=False,
        )
        report = ModelMonitor().evaluate(ref_df, cur_df, contract, config=config)
        payload = report.to_json_dict()

        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

        print(_format_terminal_summary(report))
        return 0 if report.validation_passed else 2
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
