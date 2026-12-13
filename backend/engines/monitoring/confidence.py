"""Predicted-class confidence calculation and binary label encoding utilities.

Confidence Semantics:
    - ``probability_column`` always represents ``P(y = positive_label)``.
    - Predicted-class confidence is defined relative to the *supplied*
      predicted label (NOT reconstructed with a 0.5 threshold):
        - If ``prediction == positive_label``: ``confidence = p``
        - If ``prediction == negative_label``: ``confidence = 1 - p``
    - Consequently, under custom decision thresholds (e.g., ``threshold = 0.35``),
      predicted-class confidence can be strictly below ``0.5``.
    - Predicted-class confidence is distinct from ``max(p, 1 - p)``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from backend.app.schemas.data_contract import DataContract, LabelValue


def _match_binary_label(
    value: Any,
    positive_label: LabelValue,
    negative_label: LabelValue,
) -> int | None:
    """Encode a single label value to ``1`` (positive), ``0`` (negative), or ``None``."""
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return None
    if pd.isna(value):
        return None

    # Exact match with type awareness for bool vs int
    if isinstance(value, bool):
        if isinstance(positive_label, bool) and value is positive_label:
            return 1
        if isinstance(negative_label, bool) and value is negative_label:
            return 0
        return None

    if value == positive_label and not isinstance(positive_label, bool):
        return 1
    if value == negative_label and not isinstance(negative_label, bool):
        return 0

    # Numeric string/float equivalence for numeric labels (e.g. "1" or 1.0 for 1)
    for target, encoded in ((positive_label, 1), (negative_label, 0)):
        if isinstance(target, (int, float)) and not isinstance(target, bool):
            try:
                num = float(value)
                if math.isfinite(num) and num == float(target):
                    return encoded
            except (TypeError, ValueError):
                pass
    return None


def encode_binary_labels(
    series: pd.Series,
    positive_label: LabelValue,
    negative_label: LabelValue,
) -> pd.Series:
    """Return a float64 Series of ``1.0``, ``0.0``, and ``NaN`` without mutating input."""
    encoded = [
        float(res)
        if (res := _match_binary_label(val, positive_label, negative_label)) is not None
        else np.nan
        for val in series
    ]
    return pd.Series(encoded, index=series.index, dtype="float64")


@dataclass(frozen=True)
class ConfidenceExtractionResult:
    """Extracted predicted-class confidence values and validation diagnostics."""

    confidence: pd.Series
    valid_mask: pd.Series
    valid_count: int
    missing_count: int
    invalid_count: int


def compute_predicted_class_confidence(
    df: pd.DataFrame,
    contract: DataContract,
) -> ConfidenceExtractionResult:
    """Compute predicted-class confidence from supplied predictions and probabilities.

    Does not mutate ``df``. Records with missing or invalid probabilities
    (outside ``[0, 1]`` or non-finite) or missing/invalid prediction labels
    receive ``NaN`` confidence and ``valid_mask == False``.
    """
    n = len(df)
    if (
        not contract.probability_column
        or not contract.prediction_column
        or contract.probability_column not in df.columns
        or contract.prediction_column not in df.columns
    ):
        empty = pd.Series(np.full(n, np.nan), index=df.index, dtype="float64")
        return ConfidenceExtractionResult(
            confidence=empty,
            valid_mask=pd.Series(np.zeros(n, dtype=bool), index=df.index),
            valid_count=0,
            missing_count=n,
            invalid_count=0,
        )

    prob_raw = df[contract.probability_column]
    pred_raw = df[contract.prediction_column]

    prob_num = pd.to_numeric(prob_raw, errors="coerce")
    prob_missing = prob_raw.isna()
    pred_missing = pred_raw.isna()

    prob_valid = prob_num.notna() & np.isfinite(prob_num) & (prob_num >= 0.0) & (prob_num <= 1.0)
    pred_encoded = encode_binary_labels(pred_raw, contract.positive_label, contract.negative_label)
    pred_valid = pred_encoded.notna()

    valid_mask = prob_valid & pred_valid
    missing_mask = prob_missing | pred_missing
    invalid_mask = (~valid_mask) & (~missing_mask)

    conf_values = np.full(n, np.nan, dtype=np.float64)
    pos_mask = valid_mask & (pred_encoded == 1.0)
    neg_mask = valid_mask & (pred_encoded == 0.0)

    conf_values[pos_mask.to_numpy()] = prob_num[pos_mask].to_numpy(dtype=np.float64)
    conf_values[neg_mask.to_numpy()] = 1.0 - prob_num[neg_mask].to_numpy(dtype=np.float64)

    return ConfidenceExtractionResult(
        confidence=pd.Series(conf_values, index=df.index, dtype="float64"),
        valid_mask=valid_mask,
        valid_count=int(valid_mask.sum()),
        missing_count=int(missing_mask.sum()),
        invalid_count=int(invalid_mask.sum()),
    )
