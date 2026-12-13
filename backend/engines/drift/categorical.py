"""Categorical feature drift metrics: PSI, JS distance, and Chi-square test."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats

from backend.app.schemas.drift import MissingValuePolicy
from backend.engines.drift.distribution import (
    compute_jensen_shannon_distance,
    compute_psi,
    smooth_and_normalize,
)

MISSING_CATEGORY_SENTINEL = "__MISSING__"


@dataclass(frozen=True)
class CategoricalDriftOutput:
    """Raw computed metrics and diagnostics for a single categorical feature."""

    reference_count: int
    current_count: int
    reference_missing_count: int
    current_missing_count: int
    reference_excluded_count: int
    current_excluded_count: int

    category_count: int
    unseen_categories: list[str]
    unseen_category_count: int
    unseen_category_frequency: float
    disappeared_categories: list[str]
    rare_categories: list[str]

    psi: float | None
    jensen_shannon_distance: float | None
    chi2_statistic: float | None
    chi2_p_value: float | None
    chi2_assumptions_met: bool

    computation_available: bool
    warnings: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


def _prepare_categorical_series(
    series: pd.Series,
    policy: MissingValuePolicy,
) -> tuple[pd.Series, int, int]:
    """Apply missing-value policy without merging typed values or missing markers."""
    missing_count = int(series.isna().sum())

    def category_key(value: object) -> str:
        if pd.isna(value):
            return MISSING_CATEGORY_SENTINEL
        if isinstance(value, str):
            return "str:" + value if value.startswith(MISSING_CATEGORY_SENTINEL) else value
        return f"{type(value).__name__}:{value!r}"

    if policy == MissingValuePolicy.AS_CATEGORY:
        cleaned = series.map(category_key)
        excluded_count = 0
    else:
        cleaned = series.dropna().map(category_key)
        excluded_count = missing_count
    return cleaned, missing_count, excluded_count


def evaluate_categorical_feature(
    ref_series: pd.Series,
    cur_series: pd.Series,
    *,
    smoothing_epsilon: float = 1e-6,
    min_samples: int = 30,
    max_cardinality: int = 50,
    chi2_min_expected_freq: float = 5.0,
    chi2_max_low_expected_pct: float = 0.2,
    missing_value_policy: MissingValuePolicy = MissingValuePolicy.EXCLUDE,
    rare_threshold: float = 0.01,
) -> CategoricalDriftOutput:
    """Compute categorical PSI, JS distance, and assumption-checked Chi-square test."""
    ref_clean, ref_missing, ref_excluded = _prepare_categorical_series(
        ref_series, missing_value_policy
    )
    cur_clean, cur_missing, cur_excluded = _prepare_categorical_series(
        cur_series, missing_value_policy
    )

    ref_n = int(len(ref_clean))
    cur_n = int(len(cur_clean))
    warnings: list[str] = []
    limitations: list[str] = [
        "Chi-square test requires sufficient expected cell frequencies "
        "(>= 5 in >= 80% of cells and >= 1 in all cells)."
    ]

    if ref_n < min_samples or cur_n < min_samples:
        warnings.append(
            f"Insufficient valid categorical observations "
            f"(ref={ref_n}, cur={cur_n}, min={min_samples})."
        )
        return CategoricalDriftOutput(
            reference_count=ref_n,
            current_count=cur_n,
            reference_missing_count=ref_missing,
            current_missing_count=cur_missing,
            reference_excluded_count=ref_excluded,
            current_excluded_count=cur_excluded,
            category_count=0,
            unseen_categories=[],
            unseen_category_count=0,
            unseen_category_frequency=0.0,
            disappeared_categories=[],
            rare_categories=[],
            psi=None,
            jensen_shannon_distance=None,
            chi2_statistic=None,
            chi2_p_value=None,
            chi2_assumptions_met=False,
            computation_available=False,
            warnings=warnings,
            limitations=limitations,
        )

    ref_vc = ref_clean.value_counts()
    cur_vc = cur_clean.value_counts()
    ref_cats = set(ref_vc.index)
    cur_cats = set(cur_vc.index)
    union_cats = sorted(ref_cats | cur_cats)

    unseen = sorted(cur_cats - ref_cats)
    disappeared = sorted(ref_cats - cur_cats)
    unseen_count = int(sum(int(cur_vc.get(cat, 0)) for cat in unseen))
    unseen_freq = float(unseen_count / cur_n) if cur_n > 0 else 0.0
    rare_cats = sorted(
        cat for cat, cnt in ref_vc.items() if (float(cnt) / float(ref_n)) < rare_threshold
    )

    if len(union_cats) > max_cardinality:
        warnings.append(
            f"Category cardinality ({len(union_cats)}) exceeds "
            f"maximum supported ({max_cardinality})."
        )
        return CategoricalDriftOutput(
            reference_count=ref_n,
            current_count=cur_n,
            reference_missing_count=ref_missing,
            current_missing_count=cur_missing,
            reference_excluded_count=ref_excluded,
            current_excluded_count=cur_excluded,
            category_count=len(union_cats),
            unseen_categories=unseen,
            unseen_category_count=unseen_count,
            unseen_category_frequency=unseen_freq,
            disappeared_categories=disappeared,
            rare_categories=rare_cats,
            psi=None,
            jensen_shannon_distance=None,
            chi2_statistic=None,
            chi2_p_value=None,
            chi2_assumptions_met=False,
            computation_available=False,
            warnings=warnings,
            limitations=limitations,
        )

    if unseen:
        warnings.append(
            f"Detected {len(unseen)} unseen category value(s) in current data "
            f"({unseen_count} rows): {unseen}."
        )
    if disappeared:
        warnings.append(
            f"{len(disappeared)} reference category value(s) absent in current data: {disappeared}."
        )

    ref_counts = np.array([int(ref_vc.get(cat, 0)) for cat in union_cats], dtype=np.float64)
    cur_counts = np.array([int(cur_vc.get(cat, 0)) for cat in union_cats], dtype=np.float64)

    ref_probs = smooth_and_normalize(ref_counts, smoothing_epsilon)
    cur_probs = smooth_and_normalize(cur_counts, smoothing_epsilon)

    psi = compute_psi(ref_probs, cur_probs)
    js_dist = compute_jensen_shannon_distance(ref_probs, cur_probs)

    chi2_stat: float | None = None
    chi2_p: float | None = None
    chi2_assumptions_met = False

    if len(union_cats) < 2:
        warnings.append(
            "Constant single category across both datasets; chi-square test is unavailable."
        )
    else:
        contingency = np.vstack([ref_counts, cur_counts])
        stat, pval, _, expected = stats.chi2_contingency(contingency, correction=False)
        min_expected = float(np.min(expected))
        low_expected_pct = float(np.mean(expected < chi2_min_expected_freq))

        if min_expected < 1.0 or low_expected_pct > chi2_max_low_expected_pct:
            warnings.append(
                f"Chi-square expected-frequency assumptions failed "
                f"(min_expected={min_expected:.2f}, "
                f"cells_below_{chi2_min_expected_freq}={low_expected_pct:.1%}); "
                "p-value withheld."
            )
        else:
            chi2_stat = float(stat)
            chi2_p = float(pval)
            chi2_assumptions_met = True

    return CategoricalDriftOutput(
        reference_count=ref_n,
        current_count=cur_n,
        reference_missing_count=ref_missing,
        current_missing_count=cur_missing,
        reference_excluded_count=ref_excluded,
        current_excluded_count=cur_excluded,
        category_count=len(union_cats),
        unseen_categories=unseen,
        unseen_category_count=unseen_count,
        unseen_category_frequency=unseen_freq,
        disappeared_categories=disappeared,
        rare_categories=rare_cats,
        psi=psi,
        jensen_shannon_distance=js_dist,
        chi2_statistic=chi2_stat,
        chi2_p_value=chi2_p,
        chi2_assumptions_met=chi2_assumptions_met,
        computation_available=True,
        warnings=warnings,
        limitations=limitations,
    )
