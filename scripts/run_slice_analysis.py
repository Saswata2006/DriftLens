"""Command-line runner for DriftLens Day 4 slice-based model debugging."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from backend.app.core.exceptions import DriftLensError
from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.slices import SliceConfig, SliceDefinition, SliceRankingCriterion
from backend.app.services.ingestion import load_reference_and_current
from backend.engines.data_quality import DataQualityEngine
from backend.engines.slicing import SliceDebugger
from ml.drift_simulator import get_loan_default_contract
from pydantic import ValidationError


def _load_json_model[T](path: Path, model_cls: type[T]) -> T:
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: '{path}'")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return model_cls.model_validate(raw)  # type: ignore[attr-defined, no-any-return]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run DriftLens slice-based model debugging.")
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--contract", type=Path, default=None)
    parser.add_argument("--slice-config", type=Path, default=None)
    parser.add_argument("--user-slices", type=Path, default=None)
    parser.add_argument(
        "--criterion",
        type=SliceRankingCriterion,
        default=None,
        choices=list(SliceRankingCriterion),
    )
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        contract = (
            _load_json_model(args.contract, DataContract)
            if args.contract is not None
            else get_loan_default_contract()
        )
        slice_config = (
            _load_json_model(args.slice_config, SliceConfig)
            if args.slice_config is not None
            else SliceConfig()
        )
        user_slices: list[SliceDefinition] | None = None
        if args.user_slices is not None:
            raw_list = json.loads(args.user_slices.read_text(encoding="utf-8"))
            user_slices = [SliceDefinition.model_validate(item) for item in raw_list]

        ref_df, cur_df = load_reference_and_current(
            args.reference, args.current, contract, current_include_ground_truth=False
        )
        qe = DataQualityEngine()
        ref_q = qe.evaluate(ref_df, contract, dataset_role="reference")
        cur_q = qe.evaluate(cur_df, contract, reference_df=ref_df, dataset_role="current")
        valid = ref_q.is_valid and cur_q.is_valid

        report = SliceDebugger().analyze(
            ref_df,
            cur_df,
            contract,
            slice_config=slice_config,
            user_slices=user_slices,
            ranking_criterion=args.criterion,
            validation_passed=valid,
        )
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(report.to_json_dict(), indent=2) + "\n", encoding="utf-8"
            )

        print("=== DriftLens Slice Analysis Report ===")
        print(
            f"Validation Passed: {report.validation_passed} | "
            f"Evaluated: {report.evaluated_slices_count} | "
            f"Supported: {report.supported_slices_count}"
        )
        for rs in report.ranked_slices[:10]:
            print(f"  #{rs.rank} {rs.slice_name}: {rs.reason}")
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
