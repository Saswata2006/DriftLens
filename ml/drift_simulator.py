"""Deterministic synthetic loan default dataset generator for DriftLens.

IMPORTANT:
    All datasets produced by this module are 100% synthetic and generated for
    ML observability and drift-debugging demonstrations. The probability and
    prediction outputs are produced by a frozen, hand-crafted synthetic scoring
    rule and MUST NOT be interpreted as a trained or validated production model.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from backend.app.core.logging import get_logger
from backend.app.schemas.data_contract import DataContract, MonitoringMode

logger = get_logger(__name__)

EMPLOYMENT_TYPES: tuple[str, ...] = (
    "full_time",
    "part_time",
    "self_employed",
    "contract",
)
LOAN_PURPOSES: tuple[str, ...] = (
    "debt_consolidation",
    "home_improvement",
    "auto",
    "education",
    "small_business",
)

SYNTHETIC_DECISION_THRESHOLD = 0.42


@dataclass(frozen=True)
class ScenarioSpec:
    """Configuration for a single synthetic monitoring scenario."""

    name: str
    relative_path: str
    row_count: int
    seed: int
    id_prefix: str
    description: str
    intentional_changes: list[str]
    start_timestamp: datetime


DEFAULT_SCENARIOS: tuple[ScenarioSpec, ...] = (
    ScenarioSpec(
        name="reference",
        relative_path="reference/loan_reference.csv",
        row_count=5000,
        seed=101,
        id_prefix="REF",
        description="Baseline synthetic loan default reference dataset.",
        intentional_changes=["Baseline population distribution (no drift or injected faults)."],
        start_timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="current_stable",
        relative_path="current/loan_current_stable.csv",
        row_count=2000,
        seed=102,
        id_prefix="STAB",
        description="Independently sampled current batch from the baseline population.",
        intentional_changes=[
            "Independent random stream from identical population parameters as reference."
        ],
        start_timestamp=datetime(2026, 2, 1, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="current_numerical_drift",
        relative_path="current/loan_current_numerical_drift.csv",
        row_count=2000,
        seed=103,
        id_prefix="NUMD",
        description="Current batch with deliberate numerical distribution shifts.",
        intentional_changes=[
            "Shifted income distribution downward (~25% lower median) with higher spread.",
            "Shifted loan_amount distribution upward (~35% higher mean).",
        ],
        start_timestamp=datetime(2026, 2, 8, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="current_categorical_drift",
        relative_path="current/loan_current_categorical_drift.csv",
        row_count=2000,
        seed=104,
        id_prefix="CATD",
        description="Current batch with deliberate categorical proportion shifts.",
        intentional_changes=[
            "Increased self_employed and contract proportions in employment_type.",
            "Shifted loan_purpose toward small_business and education.",
        ],
        start_timestamp=datetime(2026, 2, 15, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="current_quality_failure",
        relative_path="current/loan_current_quality_failure.csv",
        row_count=2000,
        seed=105,
        id_prefix="QUAL",
        description="Current batch with controlled data quality and schema violations.",
        intentional_changes=[
            "Injected missing values across income, credit_score, and employment_type.",
            "Injected duplicate record_id values.",
            "Injected invalid probabilities outside [0, 1] and invalid classification labels.",
            "Injected non-numeric strings and infinite values in numerical columns.",
            "Injected unexpected categorical values ('crypto_speculation', 'gig_unverified').",
        ],
        start_timestamp=datetime(2026, 2, 22, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="current_unlabeled",
        relative_path="current/loan_current_unlabeled.csv",
        row_count=2000,
        seed=106,
        id_prefix="UNLB",
        description="Unlabeled production batch where ground-truth outcomes are not yet available.",
        intentional_changes=[
            "All actual ground-truth labels are missing (NaN) to simulate delayed labels."
        ],
        start_timestamp=datetime(2026, 3, 1, 0, 0, tzinfo=UTC),
    ),
)

DAY3_MONITORING_SCENARIOS: tuple[ScenarioSpec, ...] = (
    ScenarioSpec(
        name="monitoring_stable",
        relative_path="current/loan_monitoring_stable.csv",
        row_count=2000,
        seed=201,
        id_prefix="MSTA",
        description="Day 3 stable model performance batch from baseline population.",
        intentional_changes=[
            "Independent random stream from baseline population and outcome process."
        ],
        start_timestamp=datetime(2026, 3, 8, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="monitoring_performance_degradation",
        relative_path="current/loan_monitoring_performance_degradation.csv",
        row_count=2000,
        seed=202,
        id_prefix="PDEG",
        description="Performance degradation with minimal input-feature drift.",
        intentional_changes=[
            "Features sampled from baseline distribution (minimal covariate drift).",
            "Actual outcomes shifted by +1.65 latent logit + outcome flips to degrade metrics.",
        ],
        start_timestamp=datetime(2026, 3, 15, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="monitoring_high_confidence_failures",
        relative_path="current/loan_monitoring_high_confidence_failures.csv",
        row_count=2000,
        seed=203,
        id_prefix="HCFL",
        description="Batch with elevated confirmed high-confidence incorrect predictions.",
        intentional_changes=[
            "Injected ~120 high-confidence (>= 0.92) incorrect predictions (FP and FN)."
        ],
        start_timestamp=datetime(2026, 3, 22, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="monitoring_miscalibration",
        relative_path="current/loan_monitoring_miscalibration.csv",
        row_count=2000,
        seed=204,
        id_prefix="MCAL",
        description="Batch with severe probability miscalibration (overconfident predictions).",
        intentional_changes=[
            "Applied temperature sharpening (T=0.25) to probabilities with unchanged outcomes."
        ],
        start_timestamp=datetime(2026, 3, 29, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="monitoring_partial_labels",
        relative_path="current/loan_monitoring_partial_labels.csv",
        row_count=2000,
        seed=205,
        id_prefix="PART",
        description="Batch with partial ground-truth label availability (35% labeled).",
        intentional_changes=[
            "Masked 65% of actual ground-truth labels as NaN to simulate delayed/partial feedback."
        ],
        start_timestamp=datetime(2026, 4, 5, 0, 0, tzinfo=UTC),
    ),
)

DAY4_SLICE_SCENARIOS: tuple[ScenarioSpec, ...] = (
    ScenarioSpec(
        name="slice_hidden_failure",
        relative_path="current/loan_slice_hidden_failure.csv",
        row_count=2000,
        seed=301,
        id_prefix="HSLF",
        description="Hidden failure inside loan_purpose=='small_business'.",
        intentional_changes=[
            "Flipped 75% of outcomes in loan_purpose=='small_business' (~10% of batch)."
        ],
        start_timestamp=datetime(2026, 4, 12, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="slice_composition_shift",
        relative_path="current/loan_slice_composition_shift.csv",
        row_count=2000,
        seed=302,
        id_prefix="COMP",
        description="Population composition shift toward self_employed without degradation.",
        intentional_changes=[
            "Increased self_employed prevalence from 14% to 45% with unchanged outcome rule."
        ],
        start_timestamp=datetime(2026, 4, 19, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="slice_insufficient_support",
        relative_path="current/loan_slice_insufficient_support.csv",
        row_count=2000,
        seed=303,
        id_prefix="INSF",
        description="Small segment (25 rows < min_slice_records=50) with high apparent error rate.",
        intentional_changes=[
            "Assigned 25 rows to loan_purpose=='micro_grant' with 88% error rate."
        ],
        start_timestamp=datetime(2026, 4, 26, 0, 0, tzinfo=UTC),
    ),
    ScenarioSpec(
        name="slice_label_coverage_bias",
        relative_path="current/loan_slice_label_coverage_bias.csv",
        row_count=2000,
        seed=304,
        id_prefix="BIAS",
        description="Uneven ground-truth label availability across employment_type slices.",
        intentional_changes=[
            "Retained ~95% labels for full_time and ~15% for contract/self_employed."
        ],
        start_timestamp=datetime(2026, 5, 3, 0, 0, tzinfo=UTC),
    ),
)


def get_loan_default_contract(
    monitoring_mode: MonitoringMode = MonitoringMode.FULL,
) -> DataContract:
    """Return the standard :class:`DataContract` for the synthetic loan default scenario."""
    return DataContract(
        monitoring_mode=monitoring_mode,
        record_id_column="record_id",
        numerical_features=[
            "age",
            "income",
            "loan_amount",
            "credit_score",
            "employment_years",
            "debt_to_income",
        ],
        categorical_features=["employment_type", "loan_purpose"],
        probability_column="probability",
        prediction_column="prediction",
        ground_truth_column="actual",
        timestamp_column="timestamp",
        positive_label=1,
        negative_label=0,
    )


def _sigmoid(x: np.ndarray) -> np.ndarray:
    """Numerically stable logistic sigmoid."""
    clipped = np.clip(x, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-clipped))


def _frozen_synthetic_scoring_rule(df: pd.DataFrame) -> np.ndarray:
    """Frozen, non-trained linear-logit rule producing synthetic default probabilities.

    This is a deterministic mathematical formula used solely for synthetic data
    generation and is NOT a trained ML model.
    """
    emp_risk = (
        df["employment_type"]
        .map(
            {
                "full_time": -0.25,
                "part_time": 0.25,
                "self_employed": 0.35,
                "contract": 0.20,
            }
        )
        .fillna(0.40)
    )

    purpose_risk = (
        df["loan_purpose"]
        .map(
            {
                "debt_consolidation": 0.10,
                "home_improvement": -0.15,
                "auto": -0.10,
                "education": 0.05,
                "small_business": 0.45,
            }
        )
        .fillna(0.30)
    )

    logit = (
        -0.8
        - 0.008 * (df["credit_score"].to_numpy(dtype=float) - 670.0)
        + 2.6 * (df["debt_to_income"].to_numpy(dtype=float) - 0.30)
        + 0.00003 * (df["loan_amount"].to_numpy(dtype=float) - 18000.0)
        - 0.000012 * (df["income"].to_numpy(dtype=float) - 65000.0)
        - 0.03 * (df["employment_years"].to_numpy(dtype=float) - 5.0)
        + emp_risk.to_numpy(dtype=float)
        + purpose_risk.to_numpy(dtype=float)
    )
    return np.round(_sigmoid(logit), 6)


def _sample_population(
    spec: ScenarioSpec,
    *,
    income_scale: float = 1.0,
    loan_amount_scale: float = 1.0,
    employment_probs: tuple[float, ...] = (0.62, 0.14, 0.14, 0.10),
    purpose_probs: tuple[float, ...] = (0.38, 0.22, 0.18, 0.12, 0.10),
) -> pd.DataFrame:
    """Sample a synthetic loan dataset from a parameterized population."""
    rng = np.random.default_rng(spec.seed)
    n = spec.row_count

    age = np.clip(rng.normal(loc=38.0, scale=10.5, size=n), 21, 72).astype(int)
    base_income = rng.lognormal(mean=np.log(65000 * income_scale), sigma=0.42, size=n)
    income = np.round(np.clip(base_income, 15000.0, 350000.0), 2)

    base_loan = rng.normal(
        loc=18000.0 * loan_amount_scale, scale=7500.0 * loan_amount_scale, size=n
    )
    loan_amount = np.round(np.clip(base_loan, 2000.0, 85000.0), 2)

    credit_score = np.clip(rng.normal(loc=680.0, scale=65.0, size=n), 350, 850).astype(int)
    max_emp_years = np.maximum(0.0, age - 18.0)
    employment_years = np.round(np.minimum(rng.exponential(scale=5.5, size=n), max_emp_years), 1)
    debt_to_income = np.round(np.clip(rng.beta(a=2.4, b=5.6, size=n), 0.02, 0.85), 4)

    employment_type = rng.choice(EMPLOYMENT_TYPES, size=n, p=employment_probs)
    loan_purpose = rng.choice(LOAN_PURPOSES, size=n, p=purpose_probs)

    record_id = [f"{spec.id_prefix}-{i:06d}" for i in range(1, n + 1)]
    timestamps = [(spec.start_timestamp + timedelta(minutes=5 * i)).isoformat() for i in range(n)]

    df = pd.DataFrame(
        {
            "record_id": record_id,
            "age": age,
            "income": income,
            "loan_amount": loan_amount,
            "credit_score": credit_score,
            "employment_years": employment_years,
            "debt_to_income": debt_to_income,
            "employment_type": employment_type,
            "loan_purpose": loan_purpose,
            "timestamp": timestamps,
        }
    )

    probabilities = _frozen_synthetic_scoring_rule(df)
    predictions = (probabilities >= SYNTHETIC_DECISION_THRESHOLD).astype(int)

    # Stochastic ground-truth outcomes sampled from latent risk + slight noise
    latent_noise = rng.normal(loc=0.0, scale=0.35, size=n)
    clipped_probs = np.clip(probabilities, 1e-4, 1.0 - 1e-4)
    latent_logit = np.log(clipped_probs / (1.0 - clipped_probs)) + latent_noise
    actual_prob = _sigmoid(latent_logit)
    actual = rng.binomial(n=1, p=actual_prob, size=n).astype(float)

    df["probability"] = probabilities
    df["prediction"] = predictions
    df["actual"] = actual
    return df


def _inject_quality_failures(df: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Inject controlled data quality and schema violations into a copy of ``df``."""
    rng = np.random.default_rng(seed + 10_000)
    corrupted = df.copy()
    n = len(corrupted)

    # 1. Missing values in numerical and categorical features
    corrupted.loc[rng.choice(n, size=40, replace=False), "income"] = np.nan
    corrupted.loc[rng.choice(n, size=35, replace=False), "credit_score"] = np.nan
    corrupted.loc[rng.choice(n, size=25, replace=False), "employment_type"] = np.nan

    # 2. Duplicate record IDs (overwrite 10 IDs with existing IDs)
    dup_targets = rng.choice(np.arange(10, n), size=10, replace=False)
    corrupted.loc[dup_targets, "record_id"] = corrupted.loc[0:9, "record_id"].to_numpy()

    # 3. Invalid probabilities outside [0, 1]
    corrupted.loc[0:4, "probability"] = [1.25, -0.15, 2.50, -0.01, 1.05]

    # 4. Invalid classification labels
    corrupted["prediction"] = corrupted["prediction"].astype(object)
    corrupted.loc[5:8, "prediction"] = [2, -1, "unknown", 99]
    corrupted["actual"] = corrupted["actual"].astype(object)
    corrupted.loc[9:11, "actual"] = [2, -1, "bad_label"]

    # 5. Infinite values and numerical conversion failures
    corrupted.loc[12:14, "debt_to_income"] = [np.inf, -np.inf, np.inf]
    corrupted["loan_amount"] = corrupted["loan_amount"].astype(object)
    corrupted.loc[15:18, "loan_amount"] = ["N/A_text", "corrupt", "bad_num", "NaN_str"]

    # 6. Unexpected categorical values not seen in reference
    corrupted.loc[20:25, "loan_purpose"] = "crypto_speculation"
    corrupted.loc[26:30, "employment_type"] = "gig_unverified"

    return corrupted


def _apply_day3_monitoring_distortions(
    df: pd.DataFrame,
    spec: ScenarioSpec,
) -> pd.DataFrame:
    """Apply controlled Day 3 outcome, confidence, calibration, or label-coverage changes."""
    rng = np.random.default_rng(spec.seed + 20_000)
    out = df.copy()
    n = len(out)

    if spec.name == "monitoring_stable":
        return out

    if spec.name == "monitoring_performance_degradation":
        # Shift latent outcome risk without shifting input features
        probs = np.clip(out["probability"].to_numpy(dtype=float), 1e-4, 1.0 - 1e-4)
        shifted_logit = np.log(probs / (1.0 - probs)) + 1.65 + rng.normal(0.0, 0.45, size=n)
        out["actual"] = rng.binomial(n=1, p=_sigmoid(shifted_logit), size=n).astype(float)
        # Flip an additional 12% of outcomes to degrade ranking & classification metrics
        flip_idx = rng.choice(n, size=int(0.12 * n), replace=False)
        out.loc[flip_idx, "actual"] = 1.0 - out.loc[flip_idx, "actual"]
        return out

    if spec.name == "monitoring_high_confidence_failures":
        # Inject 60 high-confidence false positives and 60 high-confidence false negatives
        fp_idx = rng.choice(n, size=60, replace=False)
        remaining = np.setdiff1d(np.arange(n), fp_idx)
        fn_idx = rng.choice(remaining, size=60, replace=False)

        out.loc[fp_idx, "probability"] = np.round(rng.uniform(0.92, 0.99, size=60), 6)
        out.loc[fp_idx, "prediction"] = 1
        out.loc[fp_idx, "actual"] = 0.0

        out.loc[fn_idx, "probability"] = np.round(rng.uniform(0.01, 0.08, size=60), 6)
        out.loc[fn_idx, "prediction"] = 0
        out.loc[fn_idx, "actual"] = 1.0
        return out

    if spec.name == "monitoring_miscalibration":
        # Overconfident temperature sharpening (T = 0.25) on probabilities
        probs = np.clip(out["probability"].to_numpy(dtype=float), 1e-4, 1.0 - 1e-4)
        logits = np.log(probs / (1.0 - probs))
        distorted = np.round(_sigmoid(logits / 0.25), 6)
        out["probability"] = distorted
        out["prediction"] = (distorted >= SYNTHETIC_DECISION_THRESHOLD).astype(int)
        return out

    if spec.name == "monitoring_partial_labels":
        mask_idx = rng.choice(n, size=int(0.65 * n), replace=False)
        out.loc[mask_idx, "actual"] = np.nan
        return out

    return out


def _apply_day4_slice_distortions(
    df: pd.DataFrame,
    spec: ScenarioSpec,
) -> pd.DataFrame:
    """Apply controlled Day 4 slice-level interventions."""
    rng = np.random.default_rng(spec.seed + 30_000)
    out = df.copy()

    if spec.name == "slice_hidden_failure":
        sb_idx = out.index[out["loan_purpose"] == "small_business"].to_numpy()
        flip_n = int(0.75 * len(sb_idx))
        chosen = rng.choice(sb_idx, size=flip_n, replace=False)
        out.loc[chosen, "actual"] = (1 - out.loc[chosen, "prediction"]).astype(float)
        return out

    if spec.name == "slice_insufficient_support":
        tiny_idx = rng.choice(out.index.to_numpy(), size=25, replace=False)
        out.loc[tiny_idx, "loan_purpose"] = "micro_grant"
        # Make 22 of 25 (~88%) wrong
        wrong_idx = tiny_idx[:22]
        out.loc[wrong_idx, "actual"] = (1 - out.loc[wrong_idx, "prediction"]).astype(float)
        return out

    if spec.name == "slice_label_coverage_bias":
        ft_idx = out.index[out["employment_type"] == "full_time"].to_numpy()
        ft_mask = rng.choice(ft_idx, size=int(0.05 * len(ft_idx)), replace=False)
        out.loc[ft_mask, "actual"] = np.nan

        other_idx = out.index[out["employment_type"].isin(["contract", "self_employed"])].to_numpy()
        other_mask = rng.choice(other_idx, size=int(0.85 * len(other_idx)), replace=False)
        out.loc[other_mask, "actual"] = np.nan
        return out

    return out


def generate_all_scenarios(
    output_dir: str | Path,
    *,
    include_monitoring_scenarios: bool = False,
    include_slice_scenarios: bool = False,
) -> dict[str, Any]:
    """Generate synthetic loan monitoring CSVs and a scenario manifest.

    Args:
        output_dir: Base data directory (typically ``data/``).
        include_monitoring_scenarios: Include the five Day 3 monitoring scenarios.
        include_slice_scenarios: Include the four Day 4 slice-debugging scenarios.

    Returns:
        Manifest dictionary documenting all generated scenarios, seeds, row
        counts, and simulation limitations.
    """
    base_dir = Path(output_dir)
    scenarios_manifest: list[dict[str, Any]] = []
    spec_list = list(DEFAULT_SCENARIOS)
    if include_monitoring_scenarios:
        spec_list.extend(DAY3_MONITORING_SCENARIOS)
    if include_slice_scenarios:
        spec_list.extend(DAY4_SLICE_SCENARIOS)

    for spec in spec_list:
        if spec.name == "current_numerical_drift":
            df = _sample_population(
                spec,
                income_scale=0.72,
                loan_amount_scale=1.35,
            )
        elif spec.name == "current_categorical_drift":
            df = _sample_population(
                spec,
                employment_probs=(0.30, 0.15, 0.33, 0.22),
                purpose_probs=(0.20, 0.12, 0.13, 0.25, 0.30),
            )
        elif spec.name == "slice_composition_shift":
            df = _sample_population(
                spec,
                employment_probs=(0.35, 0.10, 0.45, 0.10),
            )
        else:
            df = _sample_population(spec)

        if spec.name == "current_quality_failure":
            df = _inject_quality_failures(df, seed=spec.seed)
        elif spec.name == "current_unlabeled":
            df["actual"] = np.nan
        elif spec.name.startswith("monitoring_"):
            df = _apply_day3_monitoring_distortions(df, spec)
        elif spec.name.startswith("slice_"):
            df = _apply_day4_slice_distortions(df, spec)

        target_path = base_dir / spec.relative_path
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(target_path, index=False)
        except OSError as exc:
            logger.error(
                "Synthetic scenario dataset write failed",
                extra={"context": {"scenario": spec.name, "error_type": type(exc).__name__}},
            )
            raise RuntimeError("Synthetic scenario dataset write failed") from None

        scenarios_manifest.append(
            {
                "name": spec.name,
                "path": str(target_path.as_posix()),
                "row_count": int(len(df)),
                "seed": spec.seed,
                "id_prefix": spec.id_prefix,
                "is_synthetic": True,
                "description": spec.description,
                "intentional_changes": spec.intentional_changes,
            }
        )
        logger.info(
            "Generated synthetic scenario dataset",
            extra={
                "context": {
                    "scenario": spec.name,
                    "rows": len(df),
                    "seed": spec.seed,
                }
            },
        )

    manifest: dict[str, Any] = {
        "scenario_domain": "loan_default_binary_classification",
        "is_synthetic": True,
        "disclaimer": (
            "All datasets listed in this manifest are 100% synthetic. "
            "Probabilities and predictions are generated by a frozen linear-logit "
            f"rule (decision threshold={SYNTHETIC_DECISION_THRESHOLD}), NOT a trained "
            "or validated production model."
        ),
        "decision_threshold_used_by_synthetic_rule": SYNTHETIC_DECISION_THRESHOLD,
        "limitations": [
            "Feature correlations are simplified compared to real credit bureau data.",
            "Predictions come from a fixed parametric formula rather than a trained ML model.",
            "Ground-truth outcomes are stochastically sampled from the synthetic latent risk.",
        ],
        "scenarios": scenarios_manifest,
    }

    manifest_path = base_dir / "scenario_manifest.json"
    try:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        logger.error(
            "Synthetic scenario manifest write failed",
            extra={"context": {"error_type": type(exc).__name__}},
        )
        raise RuntimeError("Synthetic scenario manifest write failed") from None
    return manifest
