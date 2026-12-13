"""Tests for deterministic synthetic demo dataset generation and scenarios."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from backend.app.services.ingestion import load_csv
from backend.engines.data_quality import DataQualityEngine
from ml.drift_simulator import generate_all_scenarios, get_loan_default_contract


def test_deterministic_demo_generation(tmp_path: Path) -> None:
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"

    manifest_a = generate_all_scenarios(dir_a)
    manifest_b = generate_all_scenarios(dir_b)

    assert len(manifest_a["scenarios"]) == 6
    assert manifest_a["is_synthetic"] is True

    for sc_a, sc_b in zip(manifest_a["scenarios"], manifest_b["scenarios"], strict=True):
        assert sc_a["row_count"] == sc_b["row_count"]
        df_a = pd.read_csv(sc_a["path"])
        df_b = pd.read_csv(sc_b["path"])
        pd.testing.assert_frame_equal(df_a, df_b)


def test_non_overlapping_record_ids_and_row_counts(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(tmp_path)
    expected_counts = {
        "reference": 5000,
        "current_stable": 2000,
        "current_numerical_drift": 2000,
        "current_categorical_drift": 2000,
        "current_quality_failure": 2000,
        "current_unlabeled": 2000,
    }

    all_ids: list[set[str]] = []
    for scenario in manifest["scenarios"]:
        name = scenario["name"]
        df = pd.read_csv(scenario["path"])
        assert len(df) == expected_counts[name]
        all_ids.append(set(df["record_id"].astype(str)))

    # Verify pairwise disjoint record_id sets across all 6 scenarios
    for i in range(len(all_ids)):
        for j in range(i + 1, len(all_ids)):
            assert all_ids[i].isdisjoint(all_ids[j])


def test_expected_synthetic_scenario_changes_and_quality_reports(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(tmp_path)
    paths = {s["name"]: Path(s["path"]) for s in manifest["scenarios"]}
    contract = get_loan_default_contract()
    engine = DataQualityEngine()

    ref_df = load_csv(paths["reference"], contract=contract)
    stable_df = load_csv(paths["current_stable"], contract=contract)
    num_df = load_csv(paths["current_numerical_drift"], contract=contract)
    cat_df = load_csv(paths["current_categorical_drift"], contract=contract)
    qual_df = load_csv(paths["current_quality_failure"], contract=contract)
    unlabeled_df = load_csv(
        paths["current_unlabeled"], contract=contract, include_ground_truth=False
    )

    # 1. Stable is independently sampled (not identical) and valid
    assert not ref_df["income"].iloc[:2000].equals(stable_df["income"])
    assert engine.evaluate(stable_df, contract, reference_df=ref_df).is_valid is True

    # 2. Numerical drift shifts income downward and loan_amount upward
    assert num_df["income"].median() < ref_df["income"].median() * 0.85
    assert num_df["loan_amount"].mean() > ref_df["loan_amount"].mean() * 1.20
    assert engine.evaluate(num_df, contract, reference_df=ref_df).is_valid is True

    # 3. Categorical drift increases self_employed and small_business proportions
    ref_self_emp = (ref_df["employment_type"] == "self_employed").mean()
    cat_self_emp = (cat_df["employment_type"] == "self_employed").mean()
    assert cat_self_emp > ref_self_emp + 0.10

    ref_sb = (ref_df["loan_purpose"] == "small_business").mean()
    cat_sb = (cat_df["loan_purpose"] == "small_business").mean()
    assert cat_sb > ref_sb + 0.10
    assert engine.evaluate(cat_df, contract, reference_df=ref_df).is_valid is True

    # 4. Quality failure triggers blocking errors and unseen-category warnings
    qual_report = engine.evaluate(qual_df, contract, reference_df=ref_df)
    assert qual_report.is_valid is False
    assert qual_report.duplicate_record_id_count == 10
    assert qual_report.invalid_probability_count > 0
    assert qual_report.invalid_prediction_label_count > 0
    assert qual_report.invalid_ground_truth_label_count > 0
    assert "loan_amount" in qual_report.numerical_conversion_failures
    assert "debt_to_income" in qual_report.infinite_values
    assert "loan_purpose" in qual_report.unexpected_categorical_values

    # 5. Unlabeled batch is valid with 0% ground-truth coverage
    unlabeled_report = engine.evaluate(unlabeled_df, contract, reference_df=ref_df)
    assert unlabeled_report.is_valid is True
    assert unlabeled_report.ground_truth_coverage_pct == 0.0
