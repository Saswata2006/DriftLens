"""Tests for slice definitions, boundary semantics, type distinctions, and conjunctions."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from backend.app.schemas.slices import (
    SliceCondition,
    SliceDefinition,
    SliceOperator,
    SliceOrigin,
)
from backend.engines.slicing.definitions import apply_slice_mask, make_slice_id
from pydantic import ValidationError


def test_numerical_interval_boundary_semantics() -> None:
    df = pd.DataFrame({"x": [0.0, 10.0, 20.0, 30.0, np.nan]})
    s_def = SliceDefinition(
        slice_id=make_slice_id("x_10_20"),
        name="x in [10, 20)",
        feature_names=["x"],
        conditions=[
            SliceCondition(
                feature_name="x",
                operator=SliceOperator.INTERVAL,
                lower_bound=10.0,
                upper_bound=20.0,
                include_lower=True,
                include_upper=False,
            )
        ],
        origin=SliceOrigin.USER_DEFINED,
    )
    mask = apply_slice_mask(df, s_def)
    assert mask.tolist() == [False, True, False, False, False]


def test_category_type_distinctions_and_missing_values() -> None:
    # String "NaN" must NOT collide with np.nan
    df = pd.DataFrame({"cat": pd.Series(["NaN", np.nan, "1", 1, True], dtype=object)})

    s_nan_str = SliceDefinition(
        slice_id="s1",
        name="cat == 'NaN'",
        feature_names=["cat"],
        conditions=[SliceCondition(feature_name="cat", operator=SliceOperator.EQ, value="NaN")],
    )
    s_missing = SliceDefinition(
        slice_id="s2",
        name="cat is missing",
        feature_names=["cat"],
        conditions=[SliceCondition(feature_name="cat", operator=SliceOperator.IS_MISSING)],
    )
    s_int_1 = SliceDefinition(
        slice_id="s3",
        name="cat == 1",
        feature_names=["cat"],
        conditions=[SliceCondition(feature_name="cat", operator=SliceOperator.EQ, value=1)],
    )
    assert apply_slice_mask(df, s_nan_str).tolist() == [True, False, False, False, False]
    assert apply_slice_mask(df, s_missing).tolist() == [False, True, False, False, False]
    assert apply_slice_mask(df, s_int_1).tolist() == [False, False, False, True, False]


def test_boolean_category_does_not_match_integer_and_missing_feature_is_empty() -> None:
    df = pd.DataFrame({"group": pd.Series([True, 1, False, None], dtype=object)})
    boolean_slice = SliceDefinition(
        slice_id="bool",
        name="group true",
        feature_names=["group"],
        conditions=[SliceCondition(feature_name="group", operator=SliceOperator.EQ, value=True)],
    )
    absent_slice = SliceDefinition(
        slice_id="absent",
        name="unavailable feature",
        feature_names=["not_present"],
        conditions=[
            SliceCondition(feature_name="not_present", operator=SliceOperator.EQ, value="x")
        ],
    )
    assert apply_slice_mask(df, boolean_slice).tolist() == [True, False, False, False]
    assert apply_slice_mask(df, absent_slice).tolist() == [False] * 4
    assert apply_slice_mask(df.iloc[:0], boolean_slice).empty


def test_open_lower_and_closed_upper_interval_boundary() -> None:
    df = pd.DataFrame({"x": [9.0, 10.0, 15.0, 20.0, 21.0]})
    interval = SliceDefinition(
        slice_id="interval",
        name="10 < x <= 20",
        feature_names=["x"],
        conditions=[
            SliceCondition(
                feature_name="x",
                operator=SliceOperator.INTERVAL,
                lower_bound=10.0,
                upper_bound=20.0,
                include_lower=False,
                include_upper=True,
            )
        ],
    )
    assert apply_slice_mask(df, interval).tolist() == [False, False, True, True, False]


def test_two_feature_conjunction_and_validation() -> None:
    df = pd.DataFrame({"age": [25, 45, 45], "emp": ["ft", "ft", "pt"]})
    conj = SliceDefinition(
        slice_id="s_conj",
        name="age >= 30 AND emp == 'ft'",
        feature_names=["age", "emp"],
        conditions=[
            SliceCondition(
                feature_name="age",
                operator=SliceOperator.INTERVAL,
                lower_bound=30.0,
                include_lower=True,
                upper_open=True,
            ),
            SliceCondition(feature_name="emp", operator=SliceOperator.EQ, value="ft"),
        ],
        origin=SliceOrigin.USER_DEFINED,
    )
    assert apply_slice_mask(df, conj).tolist() == [False, True, False]

    with pytest.raises(ValidationError):
        SliceDefinition(
            slice_id="bad",
            name="dup feature",
            feature_names=["age"],
            conditions=[
                SliceCondition(feature_name="age", operator=SliceOperator.IS_MISSING),
                SliceCondition(feature_name="age", operator=SliceOperator.EQ, value=1),
            ],
        )
