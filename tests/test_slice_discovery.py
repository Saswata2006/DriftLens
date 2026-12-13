"""Tests for automatic slice discovery, quantile edges, out-of-range, and budgets."""

from __future__ import annotations

import numpy as np
import pandas as pd
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.slices import SliceCondition, SliceConfig, SliceDefinition, SliceOperator
from backend.engines.slicing.definitions import apply_slice_mask
from backend.engines.slicing.discovery import discover_slices


def test_discovery_excludes_metadata_and_handles_out_of_range_and_constants() -> None:
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        record_id_column="record_id",
        numerical_features=["const_num", "skewed_num"],
        categorical_features=["cat"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
        timestamp_column="ts",
    )
    ref_df = pd.DataFrame(
        {
            "record_id": [f"R-{i}" for i in range(40)],
            "const_num": [5.0] * 40,
            "skewed_num": [0.0] * 30 + [10.0] * 10,  # duplicate quantile edges
            "cat": ["A"] * 30 + ["B"] * 10,
            "prob": [0.2] * 40,
            "pred": [0] * 40,
            "actual": [0] * 40,
            "ts": ["2026-01-01"] * 40,
        }
    )
    cur_df = pd.DataFrame(
        {
            "record_id": [f"C-{i}" for i in range(40)],
            "const_num": [5.0] * 35 + [99.0] * 5,
            "skewed_num": [-5.0] * 5 + [0.0] * 25 + [50.0] * 10,  # out-of-range
            "cat": ["A"] * 30 + ["UNSEEN"] * 10,  # B disappeared, UNSEEN appeared
            "prob": [0.2] * 40,
            "pred": [0] * 40,
            "actual": [0] * 40,
            "ts": ["2026-02-01"] * 40,
        }
    )

    slices, _ = discover_slices(ref_df, cur_df, contract, SliceConfig(numerical_quantile_bins=4))
    discovered_features = {f for s in slices for f in s.feature_names}
    assert discovered_features == {"const_num", "skewed_num", "cat"}

    # Every finite value in current skewed_num must be covered by exactly one skewed_num slice
    skewed_slices = [s for s in slices if s.feature_names == ["skewed_num"]]
    covered = np.zeros(len(cur_df), dtype=int)
    for s in skewed_slices:
        covered += apply_slice_mask(cur_df, s).to_numpy(dtype=int)
    assert np.all(covered == 1)

    # Unseen & disappeared categories both discovered
    cat_names = {s.name for s in slices if s.feature_names == ["cat"]}
    assert "cat == 'UNSEEN'" in cat_names
    assert "cat == 'B'" in cat_names


def test_discovery_budget_and_determinism() -> None:
    contract = DataContract(
        monitoring_mode=MonitoringMode.FEATURES_ONLY,
        categorical_features=["c1", "c2"],
    )
    df = pd.DataFrame(
        {
            "c1": [f"v{i % 10}" for i in range(100)],
            "c2": [f"w{i % 10}" for i in range(100)],
        }
    )
    cfg = SliceConfig(max_slices_per_feature=4, max_total_evaluated_slices=6)
    s1, sk1 = discover_slices(df, df, contract, cfg)
    s2, sk2 = discover_slices(df, df, contract, cfg)

    assert len(s1) == 6
    assert len(sk1) > 0
    assert [s.slice_id for s in s1] == [s.slice_id for s in s2]
    assert sk1 == sk2


def test_user_slices_respect_budget_and_contract() -> None:
    contract = DataContract(monitoring_mode=MonitoringMode.FEATURES_ONLY, numerical_features=["x"])
    df = pd.DataFrame({"x": [1, 2, 3]})
    user = [
        SliceDefinition(
            slice_id=f"user_{i}",
            name=f"x={i}",
            feature_names=["x"],
            conditions=[SliceCondition(feature_name="x", operator=SliceOperator.EQ, value=i)],
        )
        for i in range(3)
    ]
    slices, skipped = discover_slices(
        df, df, contract, SliceConfig(max_total_evaluated_slices=1), user_slices=user
    )
    assert len(slices) == 1 and len(skipped) >= 2
    invalid = SliceDefinition(
        slice_id="bad",
        name="unknown",
        feature_names=["unknown"],
        conditions=[SliceCondition(feature_name="unknown", operator=SliceOperator.EQ, value=1)],
    )
    import pytest

    with pytest.raises(ValueError, match="outside the data contract"):
        discover_slices(df, df, contract, SliceConfig(), user_slices=[invalid])
