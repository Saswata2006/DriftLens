"""Shared distribution binning, smoothing, PSI, and Jensen-Shannon distance."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class BinnedDistributions:
    """Aligned reference and current probability distributions over shared bins."""

    ref_probs: np.ndarray
    cur_probs: np.ndarray
    effective_bins: int
    is_constant_reference: bool
    duplicate_edges_collapsed: bool
    out_of_range_low_count: int
    out_of_range_high_count: int


def smooth_and_normalize(counts: np.ndarray, epsilon: float) -> np.ndarray:
    """Convert raw bin counts into strictly positive, normalized probabilities.

    Adds ``epsilon`` to each bin proportion and re-normalizes so that the
    resulting distribution sums to ``1.0`` and avoids division-by-zero or
    ``log(0)`` in divergence calculations.
    """
    total = float(np.sum(counts))
    if total <= 0.0:
        raise ValueError("Cannot normalize distribution with zero total count.")
    if epsilon <= 0.0:
        raise ValueError("`epsilon` must be strictly positive.")

    proportions = counts.astype(np.float64) / total
    smoothed = proportions + float(epsilon)
    return smoothed / float(np.sum(smoothed))


def build_numerical_distributions(
    reference: np.ndarray,
    current: np.ndarray,
    *,
    num_bins: int,
    epsilon: float,
) -> BinnedDistributions:
    """Construct comparable reference and current histograms using reference quantiles.

    Out-of-range current values (below reference minimum or above reference
    maximum) are explicitly retained in the outer ``(-inf, edge_1]`` and
    ``[edge_{k-1}, +inf)`` bins rather than discarded, and their exact counts
    are reported.
    """
    if len(reference) == 0 or len(current) == 0:
        raise ValueError("Reference and current arrays must be non-empty.")

    quantiles = np.linspace(0.0, 1.0, num_bins + 1)
    raw_edges = np.quantile(reference, quantiles)
    unique_edges = np.unique(raw_edges)
    duplicate_edges_collapsed = len(unique_edges) < len(raw_edges)

    ref_min = float(unique_edges[0])
    ref_max = float(unique_edges[-1])
    out_of_range_low_count = int(np.sum(current < ref_min))
    out_of_range_high_count = int(np.sum(current > ref_max))

    if len(unique_edges) < 2:
        # Constant reference feature: compare [== constant, != constant]
        const_val = ref_min
        ref_counts = np.array([len(reference), 0], dtype=np.float64)
        cur_eq = int(np.sum(current == const_val))
        cur_neq = int(len(current) - cur_eq)
        cur_counts = np.array([cur_eq, cur_neq], dtype=np.float64)
        return BinnedDistributions(
            ref_probs=smooth_and_normalize(ref_counts, epsilon),
            cur_probs=smooth_and_normalize(cur_counts, epsilon),
            effective_bins=2,
            is_constant_reference=True,
            duplicate_edges_collapsed=True,
            out_of_range_low_count=out_of_range_low_count,
            out_of_range_high_count=out_of_range_high_count,
        )

    internal_edges = unique_edges[1:-1]
    extended_edges = np.concatenate(([-np.inf], internal_edges, [np.inf]))
    ref_counts, _ = np.histogram(reference, bins=extended_edges)
    cur_counts, _ = np.histogram(current, bins=extended_edges)

    return BinnedDistributions(
        ref_probs=smooth_and_normalize(ref_counts, epsilon),
        cur_probs=smooth_and_normalize(cur_counts, epsilon),
        effective_bins=int(len(extended_edges) - 1),
        is_constant_reference=False,
        duplicate_edges_collapsed=duplicate_edges_collapsed,
        out_of_range_low_count=out_of_range_low_count,
        out_of_range_high_count=out_of_range_high_count,
    )


def compute_psi(p_ref: np.ndarray, p_cur: np.ndarray) -> float:
    """Compute Population Stability Index (PSI) between two positive distributions.

    ``PSI = sum((p_cur - p_ref) * ln(p_cur / p_ref))``.
    Guaranteed nonnegative and finite for strictly positive normalized inputs.
    """
    psi = float(np.sum((p_cur - p_ref) * np.log(p_cur / p_ref)))
    return max(0.0, psi)


def compute_jensen_shannon_distance(p_ref: np.ndarray, p_cur: np.ndarray) -> float:
    """Compute base-2 Jensen-Shannon distance in ``[0.0, 1.0]``.

    Note:
        Jensen-Shannon *divergence* (base 2) is
        ``JSD(P || Q) = 0.5 * KL_2(P || M) + 0.5 * KL_2(Q || M)`` where
        ``M = 0.5 * (P + Q)``. Jensen-Shannon *distance* is ``sqrt(JSD)``, which
        is a true metric bounded in ``[0, 1]``.
    """
    midpoint = 0.5 * (p_ref + p_cur)
    kl_ref = float(np.sum(p_ref * np.log2(p_ref / midpoint)))
    kl_cur = float(np.sum(p_cur * np.log2(p_cur / midpoint)))
    jsd = 0.5 * (kl_ref + kl_cur)
    return float(np.sqrt(np.clip(jsd, 0.0, 1.0)))
