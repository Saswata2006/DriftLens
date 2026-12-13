"""Multiple hypothesis testing correction (Benjamini-Hochberg FDR)."""

from __future__ import annotations

import math


def benjamini_hochberg(
    p_values: dict[str, float | None],
) -> dict[str, float | None]:
    """Apply Benjamini-Hochberg FDR adjustment to a family of feature p-values.

    Args:
        p_values: Mapping of ``feature_name -> raw_p_value``. Entries with
            ``None`` or invalid values (non-finite or outside ``[0.0, 1.0]``)
            are excluded from the testing family and receive ``None``.

    Returns:
        Mapping preserving all input keys with monotonically adjusted
        p-values in ``[0.0, 1.0]`` for valid entries and ``None`` otherwise.
    """
    adjusted: dict[str, float | None] = {name: None for name in p_values}

    valid_items: list[tuple[str, float]] = [
        (name, float(p))
        for name, p in p_values.items()
        if p is not None and math.isfinite(p) and 0.0 <= float(p) <= 1.0
    ]

    m = len(valid_items)
    if m == 0:
        return adjusted

    # Sort ascending by raw p-value
    sorted_items = sorted(valid_items, key=lambda item: item[1])

    # Compute raw BH step-up values: p_(i) * m / i
    raw_bh = [p_val * m / rank for rank, (_, p_val) in enumerate(sorted_items, start=1)]

    # Enforce monotonicity from largest rank down to smallest, capped at 1.0
    monotone_bh = [0.0] * m
    running_min = 1.0
    for idx in range(m - 1, -1, -1):
        running_min = min(running_min, raw_bh[idx])
        monotone_bh[idx] = min(1.0, max(0.0, running_min))

    for (name, _), adj_p in zip(sorted_items, monotone_bh, strict=True):
        adjusted[name] = float(adj_p)

    return adjusted
