"""Slice-based model debugging engine for DriftLens."""

from backend.engines.slicing.analyzer import SliceDebugger
from backend.engines.slicing.definitions import (
    apply_condition_mask,
    apply_slice_mask,
    make_slice_id,
)
from backend.engines.slicing.discovery import discover_slices
from backend.engines.slicing.evaluator import evaluate_slice, wilson_confidence_interval
from backend.engines.slicing.ranking import rank_slices

__all__ = [
    "SliceDebugger",
    "apply_condition_mask",
    "apply_slice_mask",
    "discover_slices",
    "evaluate_slice",
    "make_slice_id",
    "rank_slices",
    "wilson_confidence_interval",
]
