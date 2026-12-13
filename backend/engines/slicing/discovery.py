"""Deterministic automatic 1D slice discovery from feature distributions."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from backend.app.schemas.data_contract import DataContract
from backend.app.schemas.slices import (
    SkippedSliceInfo,
    SliceCondition,
    SliceConfig,
    SliceDefinition,
    SliceOperator,
    SliceOrigin,
)
from backend.engines.slicing.definitions import make_slice_id


def _discover_numerical_slices(
    feature: str,
    ref_series: pd.Series,
    cur_series: pd.Series,
    config: SliceConfig,
) -> tuple[list[SliceDefinition], list[SkippedSliceInfo]]:
    """Generate reference-derived quantile interval slices plus missing slice if present."""
    slices: list[SliceDefinition] = []
    skipped: list[SkippedSliceInfo] = []

    ref_num = pd.to_numeric(ref_series, errors="coerce").to_numpy(dtype=np.float64)
    ref_finite = ref_num[np.isfinite(ref_num)]

    if len(ref_finite) > 0:
        quantiles = np.linspace(0.0, 1.0, config.numerical_quantile_bins + 1)
        unique_edges = np.unique(np.quantile(ref_finite, quantiles))

        if len(unique_edges) < 2:
            c_val = float(unique_edges[0])
            candidates = [
                (
                    f"{feature} < {c_val:.4g}",
                    SliceCondition(
                        feature_name=feature,
                        operator=SliceOperator.INTERVAL,
                        upper_bound=c_val,
                        include_upper=False,
                        lower_open=True,
                    ),
                    f"(-inf, {c_val:.4g})",
                ),
                (
                    f"{feature} == {c_val:.4g}",
                    SliceCondition(
                        feature_name=feature,
                        operator=SliceOperator.INTERVAL,
                        lower_bound=c_val,
                        upper_bound=c_val,
                        include_lower=True,
                        include_upper=True,
                    ),
                    f"[{c_val:.4g}, {c_val:.4g}]",
                ),
                (
                    f"{feature} > {c_val:.4g}",
                    SliceCondition(
                        feature_name=feature,
                        operator=SliceOperator.INTERVAL,
                        lower_bound=c_val,
                        include_lower=False,
                        upper_open=True,
                    ),
                    f"({c_val:.4g}, +inf)",
                ),
            ]
        else:
            candidates = []
            internal = [float(x) for x in unique_edges[1:-1]]
            if not internal:
                # Only 2 unique edges (min, max) -> split at midpoint or single open interval
                candidates.append(
                    (
                        f"{feature} (-inf, +inf)",
                        SliceCondition(
                            feature_name=feature,
                            operator=SliceOperator.INTERVAL,
                            lower_open=True,
                            upper_open=True,
                        ),
                        "(-inf, +inf)",
                    )
                )
            else:
                # First bin: (-inf, internal[0])
                candidates.append(
                    (
                        f"{feature} < {internal[0]:.4g}",
                        SliceCondition(
                            feature_name=feature,
                            operator=SliceOperator.INTERVAL,
                            upper_bound=internal[0],
                            include_upper=False,
                            lower_open=True,
                        ),
                        f"(-inf, {internal[0]:.4g})",
                    )
                )
                # Middle bins: [internal[i], internal[i+1])
                for idx in range(len(internal) - 1):
                    lo, hi = internal[idx], internal[idx + 1]
                    candidates.append(
                        (
                            f"{feature} in [{lo:.4g}, {hi:.4g})",
                            SliceCondition(
                                feature_name=feature,
                                operator=SliceOperator.INTERVAL,
                                lower_bound=lo,
                                upper_bound=hi,
                                include_lower=True,
                                include_upper=False,
                            ),
                            f"[{lo:.4g}, {hi:.4g})",
                        )
                    )
                # Last bin: [internal[-1], +inf)
                candidates.append(
                    (
                        f"{feature} >= {internal[-1]:.4g}",
                        SliceCondition(
                            feature_name=feature,
                            operator=SliceOperator.INTERVAL,
                            lower_bound=internal[-1],
                            include_lower=True,
                            upper_open=True,
                        ),
                        f"[{internal[-1]:.4g}, +inf)",
                    )
                )

        for label, cond, sem in candidates:
            slices.append(
                SliceDefinition(
                    slice_id=make_slice_id(
                        "auto:" + json.dumps(cond.model_dump(mode="json"), sort_keys=True)
                    ),
                    name=label,
                    feature_names=[feature],
                    conditions=[cond],
                    origin=SliceOrigin.AUTOMATIC,
                    boundary_semantics=sem,
                )
            )

    if ref_series.isna().any() or cur_series.isna().any():
        label = f"{feature} is missing"
        slices.append(
            SliceDefinition(
                slice_id=make_slice_id(f"auto:{label}"),
                name=label,
                feature_names=[feature],
                conditions=[
                    SliceCondition(feature_name=feature, operator=SliceOperator.IS_MISSING)
                ],
                origin=SliceOrigin.AUTOMATIC,
                boundary_semantics="IS NULL / NaN",
            )
        )

    if len(slices) > config.max_slices_per_feature:
        skipped.append(
            SkippedSliceInfo(
                feature_name=feature,
                reason=(
                    f"Truncated {len(slices) - config.max_slices_per_feature} slices due to "
                    f"max_slices_per_feature={config.max_slices_per_feature}."
                ),
            )
        )
        slices = slices[: config.max_slices_per_feature]

    return slices, skipped


def _discover_categorical_slices(
    feature: str,
    ref_series: pd.Series,
    cur_series: pd.Series,
    config: SliceConfig,
) -> tuple[list[SliceDefinition], list[SkippedSliceInfo]]:
    """Generate 1D categorical slices from reference and current categories."""
    slices: list[SliceDefinition] = []
    skipped: list[SkippedSliceInfo] = []

    ref_vc = ref_series.dropna().value_counts()
    cur_vc = cur_series.dropna().value_counts()

    combined_counts: dict[tuple[str, Any], int] = {}
    for val, cnt in ref_vc.items():
        key = (type(val).__name__, val)
        combined_counts[key] = combined_counts.get(key, 0) + int(cnt)
    for val, cnt in cur_vc.items():
        key = (type(val).__name__, val)
        combined_counts[key] = combined_counts.get(key, 0) + int(cnt)

    # Deterministic ordering: combined support descending, then type/value string ascending
    ordered_keys = sorted(
        combined_counts.keys(),
        key=lambda k: (-combined_counts[k], k[0], str(k[1])),
    )

    cap = min(config.max_categorical_cardinality, config.max_slices_per_feature)
    if len(ordered_keys) > cap:
        skipped.append(
            SkippedSliceInfo(
                feature_name=feature,
                reason=(
                    f"Truncated {len(ordered_keys) - cap} low-support categories "
                    f"(total={len(ordered_keys)}, cap={cap})."
                ),
            )
        )
        ordered_keys = ordered_keys[:cap]

    for _, val in ordered_keys:
        if isinstance(val, (np.integer,)):
            py_val: Any = int(val)
        elif isinstance(val, (np.floating,)):
            py_val = float(val)
        elif isinstance(val, (np.bool_,)):
            py_val = bool(val)
        else:
            py_val = val

        label = f"{feature} == {py_val!r}"
        slices.append(
            SliceDefinition(
                slice_id=make_slice_id(f"auto:{label}"),
                name=label,
                feature_names=[feature],
                conditions=[
                    SliceCondition(
                        feature_name=feature,
                        operator=SliceOperator.EQ,
                        value=py_val,
                    )
                ],
                origin=SliceOrigin.AUTOMATIC,
                boundary_semantics=f"exact match ({type(py_val).__name__})",
            )
        )

    if (ref_series.isna().any() or cur_series.isna().any()) and len(
        slices
    ) < config.max_slices_per_feature:
        label = f"{feature} is missing"
        slices.append(
            SliceDefinition(
                slice_id=make_slice_id(f"auto:{label}"),
                name=label,
                feature_names=[feature],
                conditions=[
                    SliceCondition(feature_name=feature, operator=SliceOperator.IS_MISSING)
                ],
                origin=SliceOrigin.AUTOMATIC,
                boundary_semantics="IS NULL / NaN",
            )
        )

    return slices, skipped


def discover_slices(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    contract: DataContract,
    config: SliceConfig,
    *,
    user_slices: list[SliceDefinition] | None = None,
) -> tuple[list[SliceDefinition], list[SkippedSliceInfo]]:
    """Discover 1D automatic slices from contract features and merge user-defined slices.

    Metadata columns (IDs, timestamps, probabilities, predictions, ground truth)
    are strictly excluded from automatic slice discovery.
    """
    discovered: list[SliceDefinition] = []
    skipped: list[SkippedSliceInfo] = []
    seen_ids: set[str] = set()

    if user_slices:
        for s_def in user_slices:
            if any(name not in contract.feature_columns for name in s_def.feature_names):
                raise ValueError(
                    f"User slice '{s_def.name}' references a feature outside the data contract."
                )
            if len(discovered) >= config.max_total_evaluated_slices:
                skipped.append(
                    SkippedSliceInfo(
                        feature_name=s_def.name,
                        reason=(
                            "Exceeded max_total_evaluated_slices="
                            f"{config.max_total_evaluated_slices}."
                        ),
                    )
                )
                continue
            if s_def.slice_id not in seen_ids:
                discovered.append(s_def)
                seen_ids.add(s_def.slice_id)

    all_features: list[tuple[str, str]] = [
        *((f, "numerical") for f in contract.numerical_features),
        *((f, "categorical") for f in contract.categorical_features),
    ]
    if len(all_features) > config.max_features_considered:
        for fname, _ in all_features[config.max_features_considered :]:
            skipped.append(
                SkippedSliceInfo(
                    feature_name=fname,
                    reason=f"Exceeded max_features_considered={config.max_features_considered}.",
                )
            )
        all_features = all_features[: config.max_features_considered]

    for fname, ftype in all_features:
        if len(discovered) >= config.max_total_evaluated_slices:
            skipped.append(
                SkippedSliceInfo(
                    feature_name=fname,
                    reason=(
                        f"Reached max_total_evaluated_slices={config.max_total_evaluated_slices}."
                    ),
                )
            )
            continue

        if fname not in reference_df.columns or fname not in current_df.columns:
            skipped.append(
                SkippedSliceInfo(
                    feature_name=fname,
                    reason="Feature missing from reference or current dataset.",
                )
            )
            continue

        if ftype == "numerical":
            f_slices, f_skipped = _discover_numerical_slices(
                fname, reference_df[fname], current_df[fname], config
            )
        else:
            f_slices, f_skipped = _discover_categorical_slices(
                fname, reference_df[fname], current_df[fname], config
            )

        skipped.extend(f_skipped)
        for s_def in f_slices:
            if len(discovered) >= config.max_total_evaluated_slices:
                skipped.append(
                    SkippedSliceInfo(
                        feature_name=fname,
                        reason=(
                            f"Slice '{s_def.name}' skipped due to "
                            f"max_total_evaluated_slices={config.max_total_evaluated_slices}."
                        ),
                    )
                )
                break
            if s_def.slice_id not in seen_ids:
                discovered.append(s_def)
                seen_ids.add(s_def.slice_id)

    return discovered, skipped
