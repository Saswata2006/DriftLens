"""Integration tests with Day 1 synthetic scenarios and the CLI runner."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.schemas.drift import DriftStatus
from backend.app.services.ingestion import load_csv
from backend.engines.drift import DriftDetector
from ml.drift_simulator import generate_all_scenarios, get_loan_default_contract
from scripts.run_drift_analysis import main as cli_main


def test_drift_detector_across_all_synthetic_scenarios(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(tmp_path)
    paths = {s["name"]: Path(s["path"]) for s in manifest["scenarios"]}
    contract = get_loan_default_contract()
    detector = DriftDetector()

    ref_df = load_csv(paths["reference"], contract=contract)

    # 1. Stable scenario -> stable dataset status
    stable_df = load_csv(paths["current_stable"], contract=contract)
    stable_rep = detector.detect(ref_df, stable_df, contract)
    assert stable_rep.dataset_status == DriftStatus.STABLE
    assert stable_rep.drifted_features == 0

    # 2. Numerical drift -> detects shifted income and loan_amount
    num_df = load_csv(paths["current_numerical_drift"], contract=contract)
    num_rep = detector.detect(ref_df, num_df, contract)
    num_by_name = {r.feature_name: r for r in num_rep.feature_results}
    assert num_by_name["income"].drift_detected is True
    assert num_by_name["loan_amount"].drift_detected is True
    assert num_rep.dataset_status in (
        DriftStatus.MODERATE_DRIFT,
        DriftStatus.SIGNIFICANT_DRIFT,
    )

    # 3. Categorical drift -> detects shifted employment_type and loan_purpose
    cat_df = load_csv(paths["current_categorical_drift"], contract=contract)
    cat_rep = detector.detect(ref_df, cat_df, contract)
    cat_by_name = {r.feature_name: r for r in cat_rep.feature_results}
    assert cat_by_name["employment_type"].drift_detected is True
    assert cat_by_name["loan_purpose"].drift_detected is True

    # 4. Data quality failure -> flags current_quality_valid=False with warnings
    qual_df = load_csv(paths["current_quality_failure"], contract=contract)
    qual_rep = detector.detect(ref_df, qual_df, contract)
    assert qual_rep.current_quality_valid is False
    assert len(qual_rep.quality_warnings) > 0

    # 5. Unlabeled production -> supported and identical feature results to stable/population
    unlabeled_df = load_csv(
        paths["current_unlabeled"], contract=contract, include_ground_truth=False
    )
    unlabeled_rep = detector.detect(ref_df, unlabeled_df, contract)
    assert unlabeled_rep.evaluated_features == 8
    assert unlabeled_rep.current_quality_valid is True


def test_cli_execution_and_error_handling(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(tmp_path / "data")
    paths = {s["name"]: Path(s["path"]) for s in manifest["scenarios"]}
    out_json = tmp_path / "reports" / "num_drift.json"

    # Detected drift returns exit code 0 and writes valid JSON
    exit_code = cli_main(
        [
            "--reference",
            str(paths["reference"]),
            "--current",
            str(paths["current_numerical_drift"]),
            "--output",
            str(out_json),
        ]
    )
    assert exit_code == 0
    assert out_json.exists()
    parsed = json.loads(out_json.read_text(encoding="utf-8"))
    assert parsed["evaluated_features"] == 8

    # Missing file returns nonzero exit code
    bad_exit = cli_main(
        [
            "--reference",
            str(tmp_path / "missing.csv"),
            "--current",
            str(paths["current_stable"]),
        ]
    )
    assert bad_exit != 0
