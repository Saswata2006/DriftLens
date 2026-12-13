"""Numerical feature drift metrics: KS test, PSI, Wasserstein, and JS distance."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats

from backend.engines.drift.distribution import (
    build_numerical_distributions,
    compute_jensen_shannon_distance,
    compute_psi,
)


@dataclass(frozen=True)
class NumericalDriftOutput:
    """Raw computed metrics and diagnostics for a single numerical feature."""

    reference_count: int
    current_count: int
    reference_missing_count: int
    current_missing_count: int
    reference_excluded_count: int
    current_excluded_count: int

    ks_statistic: float | None
    ks_p_value: float | None
    psi: float | None
    wasserstein_distance: float | None
    normalized_wasserstein: float | None
    jensen_shannon_distance: float | None

    effective_bins: int | None
    out_of_range_low_count: int
    out_of_range_high_count: int
    is_constant_reference: bool
    computation_available: bool
    warnings: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


def _extract_finite_numeric(series: pd.Series) -> tuple[np.ndarray, int, int]:
    """Convert a series to finite float64 values and count missing/excluded rows.

    Returns:
        ``(finite_values, missing_count, total_excluded_count)``.
    """
    missing_count = int(series.isna().sum())
    numeric = pd.to_numeric(series, errors="coerce").to_numpy(dtype=np.float64)
    finite_mask = np.isfinite(numeric)
    finite_values = numeric[finite_mask]
    excluded_count = int(len(series) - len(finite_values))
    return finite_values, missing_count, excluded_count


def evaluate_numerical_feature(
    ref_series: pd.Series,
    cur_series: pd.Series,
    *,
    num_bins: int = 10,
    smoothing_epsilon: float = 1e-6,
    min_samples: int = 30,
) -> NumericalDriftOutput:
    """Compute KS test, PSI, Wasserstein distance, and JS distance for a numerical feature."""
    ref_vals, ref_missing, ref_excluded = _extract_finite_numeric(ref_series)
    cur_vals, cur_missing, cur_excluded = _extract_finite_numeric(cur_series)

    warnings: list[str] = []
    limitations: list[str] = [
        "KS test p-values are sensitive to large sample sizes and approximate when ties exist."
    ]

    if ref_excluded > ref_missing:
        warnings.append(
            f"Excluded {ref_excluded - ref_missing} non-finite/non-numeric values from reference."
        )
    if cur_excluded > cur_missing:
        warnings.append(
            f"Excluded {cur_excluded - cur_missing} non-finite/non-numeric values from current."
        )

    ref_n = int(len(ref_vals))
    cur_n = int(len(cur_vals))

    if ref_n < min_samples or cur_n < min_samples:
        warnings.append(
            f"Insufficient finite observations (ref={ref_n}, cur={cur_n}, min={min_samples})."
        )
        return NumericalDriftOutput(
            reference_count=ref_n,
            current_count=cur_n,
            reference_missing_count=ref_missing,
            current_missing_count=cur_missing,
            reference_excluded_count=ref_excluded,
            current_excluded_count=cur_excluded,
            ks_statistic=None,
            ks_p_value=None,
            psi=None,
            wasserstein_distance=None,
            normalized_wasserstein=None,
            jensen_shannon_distance=None,
            effective_bins=None,
            out_of_range_low_count=0,
            out_of_range_high_count=0,
            is_constant_reference=False,
            computation_available=False,
            warnings=warnings,
            limitations=limitations,
        )

    ks_res = stats.ks_2samp(ref_vals, cur_vals, alternative="two-sided", method="auto")
    ks_stat = float(ks_res.statistic)
    ks_p = float(ks_res.pvalue)

    binned = build_numerical_distributions(
        ref_vals,
        cur_vals,
        num_bins=num_bins,
        epsilon=smoothing_epsilon,
    )
    if binned.is_constant_reference:
        warnings.append("Reference feature is constant; using [constant, other] comparison bins.")
    elif binned.duplicate_edges_collapsed:
        warnings.append(
            f"Duplicate quantile edges collapsed from {num_bins} to {binned.effective_bins} bins."
        )
    if binned.out_of_range_low_count > 0 or binned.out_of_range_high_count > 0:
        warnings.append(
            f"Current data has {binned.out_of_range_low_count} below-min and "
            f"{binned.out_of_range_high_count} above-max observations relative to reference."
        )

    psi = compute_psi(binned.ref_probs, binned.cur_probs)
    js_dist = compute_jensen_shannon_distance(binned.ref_probs, binned.cur_probs)

    w_dist = float(stats.wasserstein_distance(ref_vals, cur_vals))
    q75, q25 = np.quantile(ref_vals, [0.75, 0.25])
    ref_iqr = float(q75 - q25)
    ref_std = float(np.std(ref_vals))
    scale = ref_iqr if ref_iqr > 0.0 else ref_std
    if scale > 0.0:
        norm_w = float(w_dist / scale)
    else:
        norm_w = None
        warnings.append("Reference scale (IQR and std) is zero; normalized Wasserstein omitted.")

    return NumericalDriftOutput(
        reference_count=ref_n,
        current_count=cur_n,
        reference_missing_count=ref_missing,
        current_missing_count=cur_missing,
        reference_excluded_count=ref_excluded,
        current_excluded_count=cur_excluded,
        ks_statistic=ks_stat,
        ks_p_value=ks_p,
        psi=psi,
        wasserstein_distance=w_dist,
        normalized_wasserstein=norm_w,
        jensen_shannon_distance=js_dist,
        effective_bins=binned.effective_bins,
        out_of_range_low_count=binned.out_of_range_low_count,
        out_of_range_high_count=binned.out_of_range_high_count,
        is_constant_reference=binned.is_constant_reference,
        computation_available=True,
        warnings=warnings,
        limitations=limitations,
    )
