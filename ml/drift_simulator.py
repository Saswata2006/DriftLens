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


def generate_all_scenarios(output_dir: str | Path) -> dict[str, Any]:
    """Generate all six synthetic loan monitoring CSVs and a scenario manifest.

    Args:
        output_dir: Base data directory (typically ``data/``).

    Returns:
        Manifest dictionary documenting all generated scenarios, seeds, row
        counts, and simulation limitations.
    """
    base_dir = Path(output_dir)
    scenarios_manifest: list[dict[str, Any]] = []

    for spec in DEFAULT_SCENARIOS:
        if spec.name in (
            "reference",
            "current_stable",
            "current_quality_failure",
            "current_unlabeled",
        ):
            df = _sample_population(spec)
        elif spec.name == "current_numerical_drift":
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
        else:  # pragma: no cover
            raise ValueError(f"Unknown scenario: {spec.name}")

        if spec.name == "current_quality_failure":
            df = _inject_quality_failures(df, seed=spec.seed)
        elif spec.name == "current_unlabeled":
            df["actual"] = np.nan

        target_path = base_dir / spec.relative_path
        target_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(target_path, index=False)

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
                    "path": str(target_path),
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
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
