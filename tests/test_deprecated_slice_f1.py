"""Compatibility contract for the deprecated, unused slice F1 alert option."""

from pathlib import Path

from backend.app.schemas.report import UnifiedMonitoringReport
from backend.app.schemas.slices import SliceConfig
from backend.app.services.ingestion import load_csv
from backend.engines.orchestration import UnifiedMonitor
from ml.drift_simulator import generate_all_scenarios, get_loan_default_contract


def test_f1_threshold_is_explicitly_deprecated_but_old_payloads_remain_valid() -> None:
    schema = SliceConfig.model_json_schema()
    field = schema["properties"]["f1_degradation_threshold"]
    assert field["deprecated"] is True
    assert "does not trigger" in field["description"]
    assert (
        SliceConfig.model_validate({"f1_degradation_threshold": 0.25}).f1_degradation_threshold
        == 0.25
    )


def test_old_persisted_alerts_are_not_reinterpreted(tmp_path: Path) -> None:
    manifest = generate_all_scenarios(tmp_path)
    paths = {scenario["name"]: scenario["path"] for scenario in manifest["scenarios"]}
    contract = get_loan_default_contract()
    reference = load_csv(paths["reference"], contract=contract)
    current = load_csv(paths["current_stable"], contract=contract)
    report = UnifiedMonitor().run(reference, current, contract)
    payload = report.to_json_dict()
    old_alerts = payload["alert_summary"]["alerts"].copy()
    payload["alert_summary"].pop("policy_version")
    payload["alert_config"].pop("slice_min_excess_error_contribution")
    for ev in payload["slice_analysis"]["all_evaluations"]:
        ev.pop("reference_overall_accuracy_gap")
        ev.pop("current_labeled_population_share")
    restored = UnifiedMonitoringReport.model_validate(payload)
    assert restored.alert_summary.policy_version == "legacy_v1"
    assert [a.model_dump(mode="json") for a in restored.alert_summary.alerts] == old_alerts
