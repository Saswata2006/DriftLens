"""Integration and end-to-end tests for Day 3 ModelMonitor and CLI."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.schemas.data_contract import MonitoringMode
from backend.app.schemas.monitoring import DegradationStatus, MetricStatus
from backend.app.services.ingestion import load_csv
from backend.engines.monitoring import ModelMonitor
from ml.drift_simulator import generate_all_scenarios, get_loan_default_contract
from scripts.run_model_monitoring import main as cli_main


def test_model_monitor_features_only_and_unlabeled(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(tmp_path, include_monitoring_scenarios=True)
    paths = {s["name"]: Path(s["path"]) for s in manifest["scenarios"]}

    # Features-only mode
    fo_contract = get_loan_default_contract(monitoring_mode=MonitoringMode.FEATURES_ONLY)
    ref_df = load_csv(paths["reference"], contract=fo_contract)
    cur_df = load_csv(paths["monitoring_stable"], contract=fo_contract)
    fo_rep = ModelMonitor().evaluate(ref_df, cur_df, fo_contract)
    assert fo_rep.validation_passed is True
    assert fo_rep.capability.can_monitor_predictions is False
    assert fo_rep.reference_performance is None

    # Unlabeled current dataset under FULL mode
    full_contract = get_loan_default_contract(monitoring_mode=MonitoringMode.FULL)
    unlabeled_df = load_csv(
        paths["current_unlabeled"], contract=full_contract, include_ground_truth=False
    )
    un_rep = ModelMonitor().evaluate(ref_df, unlabeled_df, full_contract)
    assert un_rep.validation_passed is True
    assert un_rep.capability.can_monitor_predictions is True
    assert un_rep.capability.can_evaluate_reference_performance is True
    assert un_rep.capability.can_evaluate_current_performance is False
    assert un_rep.current_label_coverage_pct == 0.0
    assert un_rep.current_confusion_matrix is None


def test_model_monitor_all_day3_scenarios_and_quality_blocking(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(tmp_path, include_monitoring_scenarios=True)
    paths = {s["name"]: Path(s["path"]) for s in manifest["scenarios"]}
    contract = get_loan_default_contract()
    monitor = ModelMonitor()

    ref_df = load_csv(paths["reference"], contract=contract)

    # 1. Performance degradation
    deg_df = load_csv(paths["monitoring_performance_degradation"], contract=contract)
    deg_rep = monitor.evaluate(ref_df, deg_df, contract)
    assert deg_rep.validation_passed is True
    assert deg_rep.performance_comparison is not None
    deg_map = {c.metric_name: c for c in deg_rep.performance_comparison.comparisons}
    assert deg_map["accuracy"].degradation_status == DegradationStatus.DEGRADED
    assert deg_map["roc_auc"].degradation_status == DegradationStatus.DEGRADED

    # 2. High-confidence failures
    hc_df = load_csv(paths["monitoring_high_confidence_failures"], contract=contract)
    hc_rep = monitor.evaluate(ref_df, hc_df, contract)
    assert hc_rep.current_silent_failures is not None
    assert hc_rep.current_silent_failures.high_confidence_incorrect_count >= 100

    # 3. Miscalibration
    cal_df = load_csv(paths["monitoring_miscalibration"], contract=contract)
    cal_rep = monitor.evaluate(ref_df, cal_df, contract)
    assert cal_rep.current_calibration is not None
    assert cal_rep.reference_calibration is not None
    assert cal_rep.current_calibration.ece > cal_rep.reference_calibration.ece + 0.03

    # 4. Partial labels (~35% coverage)
    part_df = load_csv(paths["monitoring_partial_labels"], contract=contract)
    part_rep = monitor.evaluate(ref_df, part_df, contract)
    assert part_rep.validation_passed is True
    assert 30.0 <= (part_rep.current_label_coverage_pct or 0.0) <= 40.0
    assert part_rep.performance_comparison is not None
    assert len(part_rep.performance_comparison.comparability_warnings) >= 1

    # 5. Blocking quality failure rejects trustworthy performance reporting
    qual_df = load_csv(paths["current_quality_failure"], contract=contract)
    qual_rep = monitor.evaluate(ref_df, qual_df, contract)
    assert qual_rep.validation_passed is False
    assert len(qual_rep.blocking_errors) > 0
    assert qual_rep.current_performance is None
    assert qual_rep.metric_availability["current_performance"] == MetricStatus.BLOCKED_BY_QUALITY

    # Strict JSON serialization
    serialized = json.dumps(deg_rep.to_json_dict(), allow_nan=False)
    assert "accuracy" in serialized


def test_model_monitoring_cli_success_and_blocking_exit_codes(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(tmp_path / "data", include_monitoring_scenarios=True)
    paths = {s["name"]: Path(s["path"]) for s in manifest["scenarios"]}
    out_json = tmp_path / "reports" / "deg.json"

    # Degradation scenario succeeds with exit code 0
    rc_ok = cli_main(
        [
            "--reference",
            str(paths["reference"]),
            "--current",
            str(paths["monitoring_performance_degradation"]),
            "--output",
            str(out_json),
        ]
    )
    assert rc_ok == 0
    assert out_json.exists()

    # Quality failure returns nonzero exit code
    rc_blocked = cli_main(
        [
            "--reference",
            str(paths["reference"]),
            "--current",
            str(paths["current_quality_failure"]),
        ]
    )
    assert rc_blocked != 0
