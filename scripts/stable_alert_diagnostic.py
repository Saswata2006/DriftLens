"""Reproducible synthetic sampling diagnostic for Day 4 alert sensitivity."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from backend.app.services.ingestion import load_csv
from backend.engines.orchestration import UnifiedMonitor
from ml.drift_simulator import DEFAULT_SCENARIOS, _sample_population, get_loan_default_contract


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--first-seed", type=int, default=1000)
    parser.add_argument("--output", type=Path, default=Path("reports/stable_alert_diagnostic.json"))
    args = parser.parse_args()
    if args.count < 20 or args.first_seed < 0:
        raise ValueError("count must be at least 20 and first-seed must be nonnegative")

    contract = get_loan_default_contract()
    reference = load_csv("data/reference/loan_reference.csv", contract=contract)
    stable_spec = next(spec for spec in DEFAULT_SCENARIOS if spec.name == "current_stable")
    runs: list[dict[str, object]] = []
    for seed in range(args.first_seed, args.first_seed + args.count):
        spec = replace(stable_spec, seed=seed, id_prefix=f"DIAG{seed}")
        current = _sample_population(spec)
        report = UnifiedMonitor().run(reference, current, contract)
        monitoring = report.model_monitoring
        alerts = report.alert_summary.alerts
        runs.append(
            {
                "seed": seed,
                "status": report.overall_status.value,
                "input_drifted_features": report.input_drift.drifted_features
                if report.input_drift
                else None,
                "output_drift": {
                    name: getattr(monitoring, name).drift_detected
                    for name in ("prediction_drift", "probability_drift", "confidence_drift")
                },
                "accuracy": monitoring.current_performance.accuracy,
                "precision": monitoring.current_performance.precision,
                "f1": monitoring.current_performance.f1_score,
                "ece": monitoring.current_calibration.ece,
                "mce": monitoring.current_calibration.mce,
                "alert_counts": report.alert_summary.counts_by_severity,
                "alert_rule_ids_displayed": [a.alert_id for a in alerts],
                "high_alerts_displayed": [
                    a.model_dump(mode="json")
                    for a in alerts
                    if a.severity.value in ("high", "critical")
                ],
                "supported_slices": report.slice_analysis.supported_slices_count,
                "sparse_bin_warning": any(
                    "MCE comes from calibration bin" in w
                    for w in monitoring.current_calibration.warnings
                ),
            }
        )

    statuses = Counter(str(run["status"]) for run in runs)
    output = {
        "method": (
            "Independent stable batches from existing frozen synthetic population; "
            "not a production false-positive estimate."
        ),
        "reference": "data/reference/loan_reference.csv",
        "count": args.count,
        "first_seed": args.first_seed,
        "status_counts": dict(statuses),
        "runs": runs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"count": args.count, "status_counts": dict(statuses)}))


if __name__ == "__main__":
    main()
