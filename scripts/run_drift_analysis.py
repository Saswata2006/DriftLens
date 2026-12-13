"""Command-line runner for DriftLens statistical data drift analysis."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from backend.app.core.exceptions import DriftLensError
from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.drift import DatasetDriftReport, DriftConfig
from backend.app.services.ingestion import load_reference_and_current
from backend.engines.drift import DriftDetector
from ml.drift_simulator import get_loan_default_contract
from pydantic import ValidationError


def _load_json_model[T](path: Path, model_cls: type[T]) -> T:
    """Load and validate a Pydantic model from a JSON file."""
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: '{path}'")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return model_cls.model_validate(raw)  # type: ignore[attr-defined, no-any-return]


def _format_terminal_summary(report: DatasetDriftReport) -> str:
    """Render a concise human-readable terminal summary of drift results."""
    lines = [
        "=== DriftLens Statistical Drift Report ===",
        (
            "Monitoring Result   : INVALID INPUT"
            if report.quality_blocking_errors
            else "Monitoring Result   : VALID INPUT"
        ),
        f"Statistical Drift   : {report.dataset_status.value}",
        (
            f"Features Evaluated  : {report.evaluated_features}/{report.total_features} "
            f"(coverage: {report.evaluation_coverage:.1%})"
        ),
        (
            f"Drifted Features    : {report.drifted_features} "
            f"(significant={report.significant_drift_count}, "
            f"moderate={report.moderate_drift_count}, "
            f"drift_share={report.drift_share:.1%})"
        ),
        (
            f"Data Quality Valid  : ref={report.reference_quality_valid}, "
            f"current={report.current_quality_valid}"
        ),
        f"Blocking Quality Errors: {len(report.quality_blocking_errors)}",
        "",
        (
            f"{'Feature':<20} {'Type':<12} {'Status':<18} "
            f"{'Severity':<9} {'PSI':>8} {'JS':>8} {'Adj-p':>10}"
        ),
        "-" * 91,
    ]
    for res in report.feature_results:
        psi = res.metrics.get("psi")
        js = res.metrics.get("jensen_shannon_distance")
        psi_str = f"{psi:.4f}" if isinstance(psi, (int, float)) else "N/A"
        js_str = f"{js:.4f}" if isinstance(js, (int, float)) else "N/A"
        adj_p_str = f"{res.adjusted_p_value:.3e}" if res.adjusted_p_value is not None else "N/A"
        lines.append(
            f"{res.feature_name:<20} {res.feature_type:<12} {res.status.value:<18} "
            f"{res.severity.value:<9} {psi_str:>8} {js_str:>8} {adj_p_str:>10}"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Run DriftLens statistical data drift analysis on reference and current CSVs."
    )
    parser.add_argument(
        "--reference",
        type=Path,
        required=True,
        help="Path to the reference CSV dataset.",
    )
    parser.add_argument(
        "--current",
        type=Path,
        required=True,
        help="Path to the current CSV dataset.",
    )
    parser.add_argument(
        "--contract",
        type=Path,
        default=None,
        help="Path to a DataContract JSON file. Defaults to the demo loan-default contract.",
    )
    parser.add_argument(
        "--drift-config",
        type=Path,
        default=None,
        help="Optional path to a DriftConfig JSON file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional output path to write the machine-readable JSON drift report.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning 0 on success (including detected drift) and nonzero on errors."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        contract = (
            _load_json_model(args.contract, DataContract)
            if args.contract is not None
            else get_loan_default_contract()
        )
        drift_config = (
            _load_json_model(args.drift_config, DriftConfig)
            if args.drift_config is not None
            else DriftConfig()
        )
        ref_df, cur_df = load_reference_and_current(
            args.reference,
            args.current,
            contract,
            current_include_ground_truth=False,
        )
        detector = DriftDetector()
        report = detector.detect(ref_df, cur_df, contract, config=drift_config)
        payload = report.to_json_dict()

        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

        print(_format_terminal_summary(report))
        if report.quality_blocking_errors:
            for error in report.quality_blocking_errors:
                print(f"Blocking quality error: {error}", file=sys.stderr)
            return 2
        return 0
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
