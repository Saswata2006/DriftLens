"""Validated slice definitions and safe DataFrame filtering operations."""

from __future__ import annotations

import hashlib
import math
from typing import Any

import numpy as np
import pandas as pd

from backend.app.schemas.slices import SliceCondition, SliceDefinition, SliceOperator


def make_slice_id(name: str) -> str:
    """Create a deterministic, human-readable identifier for a slice."""
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:10]
    return f"slice_{digest}"


def _eq_mask(series: pd.Series, target: Any) -> pd.Series:
    """Compare series elements against ``target`` while preserving type distinctions.

    Prevents collisions between missing values (``NaN``/``None``) and string
    values like ``"NaN"`` or ``"None"``, and between ``bool`` and ``int``.
    """
    non_null = series.notna()
    if isinstance(target, bool):
        matched = [isinstance(v, bool) and v is target for v in series]
        return pd.Series(matched, index=series.index, dtype=bool) & non_null

    if isinstance(target, (int, float)):
        matched = [
            (
                not isinstance(v, bool)
                and isinstance(v, (int, float, np.integer, np.floating))
                and math.isfinite(float(v))
                and float(v) == float(target)
            )
            for v in series
        ]
        return pd.Series(matched, index=series.index, dtype=bool) & non_null

    # String or other exact value: do not coerce numbers to strings
    matched = [isinstance(v, str) and v == target for v in series]
    return pd.Series(matched, index=series.index, dtype=bool) & non_null


def apply_condition_mask(df: pd.DataFrame, condition: SliceCondition) -> pd.Series:
    """Evaluate a single validated :class:`SliceCondition` into a boolean mask."""
    if condition.feature_name not in df.columns:
        return pd.Series(np.zeros(len(df), dtype=bool), index=df.index)

    series = df[condition.feature_name]
    if condition.operator == SliceOperator.IS_MISSING:
        return series.isna()

    if condition.operator == SliceOperator.EQ:
        return _eq_mask(series, condition.value)

    # SliceOperator.INTERVAL
    num = pd.to_numeric(series, errors="coerce")
    mask = num.notna() & np.isfinite(num)
    if not condition.lower_open and condition.lower_bound is not None:
        if condition.include_lower:
            mask &= num >= condition.lower_bound
        else:
            mask &= num > condition.lower_bound
    if not condition.upper_open and condition.upper_bound is not None:
        if condition.include_upper:
            mask &= num <= condition.upper_bound
        else:
            mask &= num < condition.upper_bound
    return mask


def apply_slice_mask(df: pd.DataFrame, slice_def: SliceDefinition) -> pd.Series:
    """Apply all conditions of ``slice_def`` (conjunction) without mutating ``df``."""
    if len(df) == 0:
        return pd.Series(np.zeros(0, dtype=bool), index=df.index)

    mask = pd.Series(np.ones(len(df), dtype=bool), index=df.index)
    for condition in slice_def.conditions:
        mask &= apply_condition_mask(df, condition)
    return mask
