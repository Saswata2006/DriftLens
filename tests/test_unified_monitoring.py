"""End-to-end tests for Day 4 UnifiedMonitor, synthetic slice scenarios, and CLIs."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.schemas.alerts import OverallMonitoringStatus
from backend.app.schemas.slices import SliceRankingCriterion, SliceSupportStatus
from backend.app.services.ingestion import load_csv
from backend.engines.orchestration import UnifiedMonitor
from ml.drift_simulator import generate_all_scenarios, get_loan_default_contract
from scripts.run_full_monitoring import main as full_cli_main
from scripts.run_slice_analysis import main as slice_cli_main


def test_unified_monitor_day4_synthetic_scenarios(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(
        tmp_path, include_monitoring_scenarios=True, include_slice_scenarios=True
    )
    paths = {s["name"]: Path(s["path"]) for s in manifest["scenarios"]}
    contract = get_loan_default_contract()
    ref_df = load_csv(paths["reference"], contract=contract)
    monitor = UnifiedMonitor()

    # 1. Hidden slice failure: small_business degrades sharply
    hslf_df = load_csv(paths["slice_hidden_failure"], contract=contract)
    hslf_rep = monitor.run(
        ref_df,
        hslf_df,
        contract,
        ranking_criterion=SliceRankingCriterion.LARGEST_ACCURACY_DROP,
    )
    assert hslf_rep.overall_status == OverallMonitoringStatus.ACTION_REQUIRED
    assert hslf_rep.slice_analysis is not None
    assert hslf_rep.slice_analysis.ranked_slices[0].slice_name == "loan_purpose == 'small_business'"

    # 2. Composition shift: self_employed share rises without performance degradation
    comp_df = load_csv(paths["slice_composition_shift"], contract=contract)
    comp_rep = monitor.run(ref_df, comp_df, contract)
    assert comp_rep.slice_analysis is not None
    se_eval = next(
        ev
        for ev in comp_rep.slice_analysis.all_evaluations
        if ev.slice_def.name == "employment_type == 'self_employed'"
    )
    assert se_eval.population_shift.share_diff_pp > 20.0

    # 3. Insufficient support slice: micro_grant (25 rows) excluded from confirmed ranking
    insf_df = load_csv(paths["slice_insufficient_support"], contract=contract)
    insf_rep = monitor.run(ref_df, insf_df, contract)
    assert insf_rep.slice_analysis is not None
    mg_eval = next(
        ev
        for ev in insf_rep.slice_analysis.all_evaluations
        if ev.slice_def.name == "loan_purpose == 'micro_grant'"
    )
    assert mg_eval.support_status == SliceSupportStatus.INSUFFICIENT_REFERENCE_SUPPORT
    assert "loan_purpose == 'micro_grant'" not in [
        r.slice_name for r in insf_rep.slice_analysis.ranked_slices
    ]

    # 4. Label coverage bias: triggers label_coverage_bias warning
    bias_df = load_csv(paths["slice_label_coverage_bias"], contract=contract)
    bias_rep = monitor.run(ref_df, bias_df, contract)
    assert any(
        a.metric_name == "slice_label_coverage_spread" for a in bias_rep.alert_summary.alerts
    )

    # 5. Unlabeled -> limited_visibility
    unlb_df = load_csv(paths["current_unlabeled"], contract=contract, include_ground_truth=False)
    unlb_rep = monitor.run(ref_df, unlb_df, contract)
    assert unlb_rep.overall_status == OverallMonitoringStatus.LIMITED_VISIBILITY

    # 6. Quality failure -> invalid_input
    qual_df = load_csv(paths["current_quality_failure"], contract=contract)
    qual_rep = monitor.run(ref_df, qual_df, contract)
    assert qual_rep.overall_status == OverallMonitoringStatus.INVALID_INPUT

    # Strict JSON serialization
    serialized = json.dumps(hslf_rep.to_json_dict(), allow_nan=False)
    assert "small_business" in serialized


def test_day4_clis_exit_codes_and_outputs(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(
        tmp_path / "data", include_monitoring_scenarios=True, include_slice_scenarios=True
    )
    paths = {s["name"]: Path(s["path"]) for s in manifest["scenarios"]}

    out_slice = tmp_path / "reports" / "slice.json"
    out_full = tmp_path / "reports" / "full.json"

    assert (
        slice_cli_main(
            [
                "--reference",
                str(paths["reference"]),
                "--current",
                str(paths["slice_hidden_failure"]),
                "--output",
                str(out_slice),
            ]
        )
        == 0
    )
    assert out_slice.exists()

    assert (
        full_cli_main(
            [
                "--reference",
                str(paths["reference"]),
                "--current",
                str(paths["slice_hidden_failure"]),
                "--output",
                str(out_full),
            ]
        )
        == 0
    )
    assert out_full.exists()

    # Invalid input returns exit code 2
    assert (
        full_cli_main(
            [
                "--reference",
                str(paths["reference"]),
                "--current",
                str(paths["current_quality_failure"]),
            ]
        )
        == 2
    )
