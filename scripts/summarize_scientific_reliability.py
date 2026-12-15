"""Validate paired synthetic evaluation outputs and render compact SVG figures."""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter
from html import escape
from pathlib import Path


def wilson(successes: int, count: int) -> list[float]:
    if count == 0:
        return [0.0, 0.0]
    z = 1.959963984540054
    p = successes / count
    denominator = 1 + z * z / count
    center = (p + z * z / (2 * count)) / denominator
    half = z / denominator * math.sqrt(p * (1 - p) / count + z * z / (4 * count**2))
    return [0.0 if successes == 0 else max(0.0, center - half), min(1.0, center + half)]


def actionable(run: dict) -> bool:
    return run["status"] in ("action_required", "critical")


def detected(run: dict) -> bool:
    """Mechanism-specific detection, independent of the run's aggregate status."""
    name = run["scenario"]
    rules = run["alert_rules"]
    if name in ("current_numerical_drift", "current_categorical_drift", "slice_composition_shift"):
        return bool(run["input_drifted_features"])
    if name == "monitoring_high_confidence_failures":
        return any(
            "high_confidence_error_rate" in rule and rule.endswith((":high", ":critical"))
            for rule in rules
        )
    if name == "monitoring_miscalibration":
        return any(
            rule.startswith(("calibration:ece:", "calibration:brier_score:")) for rule in rules
        )
    if name == "slice_hidden_failure":
        return "slice_performance:accuracy_drop:high" in rules
    if name.startswith("monitoring_") and "degradation" in name:
        return any(
            rule.startswith("model_performance:") and rule.endswith((":high", ":critical"))
            for rule in rules
        )
    if name == "current_quality_failure":
        return run["status"] == "invalid_input"
    if name == "current_unlabeled":
        return run["status"] == "limited_visibility"
    if name == "monitoring_partial_labels":
        return "monitoring_availability:label_coverage_pct:warning" in rules
    if name == "slice_label_coverage_bias":
        return "monitoring_availability:slice_label_coverage_spread:warning" in rules
    if name == "class_imbalance":
        return any(
            rule.startswith("model_performance:") and rule.endswith(":high") for rule in rules
        )
    if name == "unseen_category":
        return any(rule.startswith("data_quality:UNEXPECTED_CATEGORICAL_VALUES:") for rule in rules)
    raise ValueError(f"No mechanism-specific detection definition for {name}")


DETECTION_SCENARIOS = {
    "class_imbalance",
    "current_categorical_drift",
    "current_numerical_drift",
    "current_quality_failure",
    "current_unlabeled",
    "monitoring_high_confidence_failures",
    "monitoring_mild_degradation",
    "monitoring_miscalibration",
    "monitoring_moderate_degradation",
    "monitoring_partial_labels",
    "monitoring_performance_degradation",
    "slice_composition_shift",
    "slice_hidden_failure",
    "slice_label_coverage_bias",
    "unseen_category",
}


def rate(runs: list[dict], predicate) -> dict:
    positives = sum(bool(predicate(run)) for run in runs)
    return {
        "numerator": positives,
        "denominator": len(runs),
        "rate": positives / len(runs),
        "wilson_95": wilson(positives, len(runs)),
    }


def metrics(runs: list[dict]) -> dict:
    stable = [run for run in runs if run["scenario"] == "current_stable"]
    counts = sorted(run["raw_alert_count"] for run in stable)
    return {
        "stable_batches": len(stable),
        "stable_warning": rate(stable, lambda run: run["status"] == "warning"),
        "stable_action_required": rate(stable, lambda run: run["status"] == "action_required"),
        "stable_critical": rate(stable, lambda run: run["status"] == "critical"),
        "stable_actionable": rate(stable, actionable),
        "stable_raw_alerts": {
            "mean": statistics.mean(counts),
            "median": statistics.median(counts),
            "p90_nearest_rank": counts[math.ceil(0.9 * len(counts)) - 1],
        },
        "mean_runtime_seconds": statistics.mean(run["seconds"] for run in runs),
        "mechanism_detection": {
            name: rate([r for r in runs if r["scenario"] == name], detected)
            for name in sorted({r["scenario"] for r in runs} & DETECTION_SCENARIOS)
        },
        "mechanism_actionable": {
            name: rate([r for r in runs if r["scenario"] == name], actionable)
            for name in sorted({r["scenario"] for r in runs} - {"current_stable"})
        },
        "stable_rule_frequency": dict(
            Counter(rule for run in stable for rule in run["alert_rules"])
        ),
        "grouped_actionable_count": None,
    }


def bars(
    title: str,
    labels: list[str],
    first: list[float],
    second: list[float],
    path: Path,
    *,
    percent: bool = False,
) -> None:
    width, height = 1000, 430
    maximum = max([1.0, *first, *second])
    chart_top, chart_bottom = 80, 330
    group_width = 880 / len(labels)
    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img"><title>{escape(title)}</title>'
        ),
        '<rect width="1000" height="430" fill="#ffffff"/>',
        (
            '<text x="40" y="42" font-size="24" font-family="system-ui" '
            f'font-weight="700" fill="#17343d">{escape(title)}</text>'
        ),
        '<path d="M55 330H970" stroke="#6c8790"/>',
    ]
    for index, label in enumerate(labels):
        x = 65 + index * group_width
        for offset, value, color in ((0, first[index], "#ad6436"), (1, second[index], "#168176")):
            bar_height = (value / maximum) * (chart_bottom - chart_top)
            bar_x = x + 10 + offset * 36
            parts.append(
                f'<rect x="{bar_x:.1f}" y="{chart_bottom - bar_height:.1f}" '
                f'width="30" height="{bar_height:.1f}" fill="{color}"/>'
            )
            shown = f"{value:.0%}" if percent else f"{value:.1f}"
            parts.append(
                f'<text x="{bar_x + 15:.1f}" y="{chart_bottom - bar_height - 7:.1f}" '
                'text-anchor="middle" font-size="12" font-family="system-ui" '
                f'fill="#17343d">{escape(shown)}</text>'
            )
        parts.append(
            f'<text x="{x + 43:.1f}" y="356" text-anchor="middle" font-size="12" '
            f'font-family="system-ui" fill="#17343d">{escape(label)}</text>'
        )
    parts.extend(
        [
            '<rect x="58" y="385" width="14" height="14" fill="#ad6436"/>',
            '<text x="80" y="397" font-size="14" font-family="system-ui" '
            'fill="#17343d">Baseline</text>',
            '<rect x="180" y="385" width="14" height="14" fill="#168176"/>',
            '<text x="202" y="397" font-size="14" font-family="system-ui" '
            'fill="#17343d">Frozen policy</text>',
            "</svg>",
        ]
    )
    path.write_text("".join(parts), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("final", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("docs/research"))
    args = parser.parse_args()
    base = json.loads(args.baseline.read_text())
    final = json.loads(args.final.read_text())

    def by_key(doc: dict) -> dict:
        return {(r["scenario"], r["seed"]): r for r in doc["runs"]}

    base_runs, final_runs = by_key(base), by_key(final)
    if base_runs.keys() != final_runs.keys():
        raise ValueError("Baseline and final scenario/seed pairs differ")
    for key in base_runs:
        for field in ("reference_sha256", "current_sha256", "reference_records", "current_records"):
            if base_runs[key][field] != final_runs[key][field]:
                raise ValueError(f"Input pair differs for {key}: {field}")
    stable_keys = [key for key in base_runs if key[0] == "current_stable"]
    paired = {
        "actionable_to_nonactionable": sum(
            actionable(base_runs[k]) and not actionable(final_runs[k]) for k in stable_keys
        ),
        "nonactionable_to_actionable": sum(
            not actionable(base_runs[k]) and actionable(final_runs[k]) for k in stable_keys
        ),
    }
    result = {
        "paired_batches": len(base_runs),
        "stable_paired_batches": len(stable_keys),
        "paired_stable_discordance": paired,
        "baseline": metrics(list(base_runs.values())),
        "final": metrics(list(final_runs.values())),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "heldout-summary.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    plots = args.output_dir / "plots"
    plots.mkdir(exist_ok=True)
    baseline_stable = [base_runs[k] for k in stable_keys]
    final_stable = [final_runs[k] for k in stable_keys]
    buckets = [(0, 4), (5, 9), (10, 14), (15, 19), (20, 29), (30, 99)]
    bars(
        "Stable raw alert count distribution",
        [f"{lo}–{hi}" for lo, hi in buckets],
        [sum(lo <= r["raw_alert_count"] <= hi for r in baseline_stable) for lo, hi in buckets],
        [sum(lo <= r["raw_alert_count"] <= hi for r in final_stable) for lo, hi in buckets],
        plots / "stable-alert-counts.svg",
    )
    labels = ["Warning", "Action required", "Critical", "Actionable"]
    keys = ["stable_warning", "stable_action_required", "stable_critical", "stable_actionable"]
    bars(
        "Held-out stable batch status rates",
        labels,
        [result["baseline"][k]["rate"] for k in keys],
        [result["final"][k]["rate"] for k in keys],
        plots / "stable-status-rates.svg",
        percent=True,
    )
    severity = [
        "monitoring_mild_degradation",
        "monitoring_moderate_degradation",
        "monitoring_performance_degradation",
        "slice_hidden_failure",
    ]
    bars(
        "Mechanism-specific detection sensitivity",
        ["Mild", "Moderate", "Severe", "Hidden slice"],
        [result["baseline"]["mechanism_detection"][k]["rate"] for k in severity],
        [result["final"]["mechanism_detection"][k]["rate"] for k in severity],
        plots / "detection-sensitivity.svg",
        percent=True,
    )
    rules = [
        "slice_performance:error_contribution_share:warning",
        "slice_performance:overall_accuracy_gap:warning",
        "slice_performance:overall_accuracy_gap:high",
        "model_performance:degraded_metric_count:high",
        "calibration:mce:info",
    ]
    bars(
        "Stable displayed finding frequency",
        ["Error share", "Slice gap warn", "Slice gap high", "Metrics high", "Sparse MCE"],
        [result["baseline"]["stable_rule_frequency"].get(k, 0) for k in rules],
        [result["final"]["stable_rule_frequency"].get(k, 0) for k in rules],
        plots / "rule-frequencies.svg",
    )
    bars(
        "Calibration signals in stable batches",
        ["Sparse MCE info", "ECE warning", "Brier warning"],
        [
            result["baseline"]["stable_rule_frequency"].get(k, 0)
            for k in (
                "calibration:mce:info",
                "calibration:ece:warning",
                "calibration:brier_score:warning",
            )
        ],
        [
            result["final"]["stable_rule_frequency"].get(k, 0)
            for k in (
                "calibration:mce:info",
                "calibration:ece:warning",
                "calibration:brier_score:warning",
            )
        ],
        plots / "calibration-diagnostics.svg",
    )
    points = []
    for title, filename in (
        ("C0", "development-baseline.json"),
        ("C1", "development-candidate-1.json"),
        ("C2", "development-candidate-2.json"),
        ("C3", "development-candidate-3.json"),
    ):
        candidate = json.loads((args.output_dir / filename).read_text())
        stable = [r for r in candidate["runs"] if r["scenario"] == "current_stable"]
        severe = [
            r for r in candidate["runs"] if r["scenario"] == "monitoring_performance_degradation"
        ]
        points.append(
            (
                title,
                sum(map(actionable, stable)) / len(stable),
                sum(map(actionable, severe)) / len(severe),
            )
        )
    figure = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="430" '
        'viewBox="0 0 1000 430" role="img">'
        "<title>Development false-alert versus severe-detection trade-off</title>"
        '<rect width="1000" height="430" fill="#ffffff"/>'
        '<text x="40" y="42" font-size="24" font-family="system-ui" '
        'font-weight="700" fill="#17343d">Development alert trade-off</text>'
        '<path d="M100 70V340H930" fill="none" stroke="#6c8790"/>'
        '<text x="360" y="390" font-size="15" font-family="system-ui" '
        'fill="#17343d">Stable actionable rate →</text>'
        '<text x="107" y="63" font-size="15" font-family="system-ui" '
        'fill="#17343d">Severe detection ↑</text>'
    ]
    for index, (title, x_rate, y_rate) in enumerate(points):
        x = 100 + 800 * x_rate / 0.5
        y = 340 - 250 * y_rate
        figure.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" fill="#168176"/>'
            f'<text x="{x + 11:.1f}" y="{y - 10 - 18 * (index % 2):.1f}" '
            f'font-size="14" font-family="system-ui" fill="#17343d">'
            f"{title} ({x_rate:.0%}, {y_rate:.0%})</text>"
        )
    figure.append("</svg>")
    (plots / "alert-tradeoff.svg").write_text("".join(figure), encoding="utf-8")
    print(
        json.dumps(
            {
                "paired_batches": len(base_runs),
                "stable_actionable_baseline": result["baseline"]["stable_actionable"],
                "stable_actionable_final": result["final"]["stable_actionable"],
                "paired_stable_discordance": paired,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
