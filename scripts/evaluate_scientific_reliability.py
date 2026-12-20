"""Deterministic, independent synthetic alert evaluation; see docs/research protocol."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
from backend.engines.orchestration import UnifiedMonitor
from ml.drift_simulator import (
    DAY3_MONITORING_SCENARIOS,
    DAY4_SLICE_SCENARIOS,
    DEFAULT_SCENARIOS,
    _apply_day3_monitoring_distortions,
    _apply_day4_slice_distortions,
    _inject_quality_failures,
    _sample_population,
    _sigmoid,
    get_loan_default_contract,
)

SCENARIOS = {
    spec.name: spec
    for spec in (*DEFAULT_SCENARIOS, *DAY3_MONITORING_SCENARIOS, *DAY4_SLICE_SCENARIOS)
}
PARTITIONS = {
    "development": (2000, 100, 10),
    "validation": (3000, 50, 5),
    "heldout": (4000, 100, 10),
}
FAILURES = (
    "current_numerical_drift",
    "current_categorical_drift",
    "monitoring_performance_degradation",
    "monitoring_high_confidence_failures",
    "monitoring_miscalibration",
    "slice_hidden_failure",
    "slice_composition_shift",
    "monitoring_partial_labels",
    "current_unlabeled",
    "monitoring_mild_degradation",
    "monitoring_moderate_degradation",
    "class_imbalance",
    "small_sample",
    "unseen_category",
    "slice_insufficient_support",
    "slice_label_coverage_bias",
    "current_quality_failure",
)


def evaluate_pair(seed: int, name: str) -> dict[str, object]:
    reference_spec = replace(SCENARIOS["reference"], seed=10000 + seed, id_prefix=f"R{seed}")
    source_spec = SCENARIOS.get(name, SCENARIOS["current_stable"])
    current_spec = replace(
        source_spec,
        seed=seed,
        row_count=150 if name == "small_sample" else (1000, 2000, 5000)[seed % 3],
        id_prefix=f"C{seed}",
    )
    reference = _sample_population(reference_spec)
    options: dict[str, object] = {}
    if name == "current_numerical_drift":
        options = {"income_scale": 0.75, "loan_amount_scale": 1.35}
    elif name == "current_categorical_drift":
        options = {
            "employment_probs": (0.30, 0.10, 0.40, 0.20),
            "purpose_probs": (0.19, 0.16, 0.11, 0.22, 0.32),
        }
    elif name == "slice_composition_shift":
        options = {"employment_probs": (0.37, 0.08, 0.45, 0.10)}
    current = _sample_population(current_spec, **options)
    if name in {spec.name for spec in DAY3_MONITORING_SCENARIOS}:
        current = _apply_day3_monitoring_distortions(current, current_spec)
    elif name in {spec.name for spec in DAY4_SLICE_SCENARIOS}:
        current = _apply_day4_slice_distortions(current, current_spec)
    elif name == "current_unlabeled":
        current["actual"] = float("nan")
    elif name == "current_quality_failure":
        current = _inject_quality_failures(current, seed=seed)
    elif name in ("monitoring_mild_degradation", "monitoring_moderate_degradation"):
        logit_shift, flip_share = (
            (0.4, 0.02) if name == "monitoring_mild_degradation" else (0.8, 0.06)
        )
        rng = np.random.default_rng(seed + 20_000)
        probabilities = np.clip(current["probability"].to_numpy(dtype=float), 1e-4, 1 - 1e-4)
        logits = np.log(probabilities / (1 - probabilities)) + logit_shift
        current["actual"] = rng.binomial(1, _sigmoid(logits), size=len(current)).astype(float)
        flips = rng.choice(len(current), size=int(flip_share * len(current)), replace=False)
        current.loc[flips, "actual"] = 1 - current.loc[flips, "actual"]
    elif name == "unseen_category":
        rng = np.random.default_rng(seed + 40_000)
        indices = rng.choice(len(current), size=max(1, int(0.05 * len(current))), replace=False)
        current.loc[indices, "loan_purpose"] = "micro_grant"
    elif name == "class_imbalance":
        rng = np.random.default_rng(seed + 50_000)
        positive = current.index[current["actual"] == 1.0].to_numpy()
        negative = current.index[current["actual"] == 0.0].to_numpy()
        target_pos = min(len(positive), int(0.10 * len(current)))
        target_neg = min(len(negative), len(current) - target_pos)
        selected = np.concatenate(
            [
                rng.choice(positive, size=target_pos, replace=False),
                rng.choice(negative, size=target_neg, replace=False),
            ]
        )
        current = current.iloc[selected].reset_index(drop=True)

    started = time.perf_counter()
    report = UnifiedMonitor().run(reference, current, get_loan_default_contract())
    alerts = report.alert_summary
    return {
        "seed": seed,
        "scenario": name,
        "reference_records": len(reference),
        "current_records": len(current),
        "reference_sha256": hashlib.sha256(reference.to_csv(index=False).encode()).hexdigest(),
        "current_sha256": hashlib.sha256(current.to_csv(index=False).encode()).hexdigest(),
        "status": report.overall_status.value,
        "raw_alert_count": alerts.total_alerts,
        "counts_by_severity": alerts.counts_by_severity,
        "alert_rules": [
            f"{a.alert_type.value}:{a.metric_name}:{a.severity.value}" for a in alerts.alerts
        ],
        "input_drifted_features": report.input_drift.drifted_features
        if report.input_drift
        else None,
        "supported_slices": report.slice_analysis.supported_slices_count
        if report.slice_analysis
        else 0,
        "seconds": round(time.perf_counter() - started, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("partition", choices=PARTITIONS)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stable-only", action="store_true")
    parser.add_argument("--scenario", action="append", choices=FAILURES)
    args = parser.parse_args()
    first_seed, stable_count, failure_count = PARTITIONS[args.partition]
    runs = (
        [
            evaluate_pair(seed, "current_stable")
            for seed in range(first_seed, first_seed + stable_count)
        ]
        if not args.scenario
        else []
    )
    if not args.stable_only:
        for index, name in enumerate(FAILURES, start=1):
            if args.scenario and name not in args.scenario:
                continue
            for offset in range(failure_count):
                runs.append(evaluate_pair(first_seed + index * 100 + offset, name))
    summary = {
        name: {
            "count": len(group),
            "statuses": dict(Counter(str(run["status"]) for run in group)),
            "mean_raw_alerts": sum(int(run["raw_alert_count"]) for run in group) / len(group),
            "mean_seconds": sum(float(run["seconds"]) for run in group) / len(group),
            "alert_rules": dict(Counter(rule for run in group for rule in run["alert_rules"])),
        }
        for name in sorted({str(run["scenario"]) for run in runs})
        if (group := [run for run in runs if run["scenario"] == name])
    }
    result = {
        "protocol": "docs/research/scientific-reliability-protocol.md",
        "partition": args.partition,
        "python": platform.python_version(),
        "summary": summary,
        "runs": runs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"partition": args.partition, "summary": summary}, indent=2))


if __name__ == "__main__":
    main()
