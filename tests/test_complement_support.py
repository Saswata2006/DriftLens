"""Controlled complement support and accuracy-gap regression tests."""

from __future__ import annotations

import pandas as pd
import pytest
from backend.app.schemas.alerts import AlertConfig
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import MonitoringConfig
from backend.app.schemas.slices import (
    SliceAnalysisReport,
    SliceCondition,
    SliceConfig,
    SliceDefinition,
    SliceOperator,
    SliceRankingCriterion,
    SliceSupportStatus,
)
from backend.engines.alerts.rules import evaluate_slice_alerts
from backend.engines.slicing.evaluator import evaluate_slice
from backend.engines.slicing.ranking import rank_slices


def _case(
    complement_records: int, complement_labels: int, index_style: str
) -> tuple[pd.DataFrame, DataContract, SliceDefinition, int]:
    """Slice: 30/60 correct. Complement: first four of five labeled rows correct."""
    slice_count = 60
    total = slice_count + complement_records
    predictions = [i % 2 for i in range(total)]
    actuals: list[int | None] = []
    for pos, prediction in enumerate(predictions):
        if pos < slice_count:
            actuals.append(prediction if pos % 4 < 2 else 1 - prediction)
        else:
            within = pos - slice_count
            if within >= complement_labels:
                actuals.append(None)
            else:
                actuals.append(prediction if within % 5 != 4 else 1 - prediction)
    df = pd.DataFrame(
        {
            "x": range(total),
            "group": ["slice"] * slice_count + ["complement"] * complement_records,
            "prob": [0.9 if prediction else 0.1 for prediction in predictions],
            "pred": predictions,
            "actual": actuals,
        }
    )
    if index_style == "duplicate":
        df.index = [f"id-{i // 2}" for i in range(total)]
    elif index_style == "nondefault":
        df.index = range(1000, 1000 + 3 * total, 3)
    contract = DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        categorical_features=["group"],
        probability_column="prob",
        prediction_column="pred",
        ground_truth_column="actual",
    )
    definition = SliceDefinition(
        slice_id="slice-group",
        name="slice group",
        feature_names=["group"],
        conditions=[SliceCondition(feature_name="group", operator=SliceOperator.EQ, value="slice")],
    )
    correct_complement = sum(i % 5 != 4 for i in range(complement_labels))
    return df, contract, definition, correct_complement


@pytest.mark.parametrize(
    ("records", "labels"),
    [
        (0, 0),
        (49, 49),
        (50, 50),
        (51, 51),
        (60, 49),
        (60, 50),
        (60, 51),
        (60, 0),
        (60, 30),
    ],
)
@pytest.mark.parametrize("index_style", ["default", "nondefault", "duplicate"])
def test_complement_support_and_independent_accuracy(
    records: int, labels: int, index_style: str
) -> None:
    df, contract, definition, correct_complement = _case(records, labels, index_style)
    original = df.copy(deep=True)
    config = SliceConfig(
        overall_gap_threshold=1.0,
        complement_gap_threshold=0.05,
        accuracy_degradation_threshold=1.0,
    )
    result = evaluate_slice(
        definition,
        df,
        df,
        contract,
        config,
        MonitoringConfig(),
        overall_cur_accuracy=None,
    )
    pd.testing.assert_frame_equal(df, original)
    assert result.support_status == SliceSupportStatus.SUPPORTED
    assert result.current_total_records == 60
    assert result.current_labeled_records == 60
    assert result.current_performance is not None
    assert result.current_performance.accuracy == pytest.approx(30 / 60)

    sufficient = records >= 50 and labels >= 50
    if sufficient:
        complement_accuracy = correct_complement / labels
        expected_gap = 0.5 - complement_accuracy
        assert result.complement_accuracy_gap == pytest.approx(expected_gap)
        ranked = rank_slices(
            [result],
            config,
            criterion=SliceRankingCriterion.LARGEST_COMPLEMENT_ACCURACY_GAP,
        )
        assert len(ranked) == 1
        assert ranked[0].score == pytest.approx(expected_gap)
        assert not any("comparison unavailable" in warning for warning in result.warnings)
    else:
        assert result.complement_accuracy_gap is None
        assert result.complement_f1_gap is None
        assert any("comparison unavailable" in warning for warning in result.warnings)
        assert (
            rank_slices(
                [result],
                config,
                criterion=SliceRankingCriterion.LARGEST_COMPLEMENT_ACCURACY_GAP,
            )
            == []
        )

    current_rank = rank_slices([result], config, criterion=SliceRankingCriterion.LOWEST_ACCURACY)
    assert [item.slice_id for item in current_rank] == [definition.slice_id]

    analysis = SliceAnalysisReport(
        validation_passed=True,
        total_discovered_slices=1,
        evaluated_slices_count=1,
        supported_slices_count=1,
        insufficient_support_count=0,
        ranking_criterion=SliceRankingCriterion.LOWEST_ACCURACY,
        all_evaluations=[result],
        config=config,
    )
    alerts, _, _ = evaluate_slice_alerts(analysis, config, AlertConfig())
    complement_alerts = [a for a in alerts if a.metric_name == "complement_accuracy_gap"]
    if sufficient:
        assert len(complement_alerts) == int(expected_gap <= -0.05)
    else:
        assert complement_alerts == []
    assert all(a.severity.value != "high" for a in complement_alerts)
