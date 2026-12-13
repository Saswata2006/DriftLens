"""Independent Day 3 boundary and mathematical regression checks."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from backend.app.schemas.monitoring import MetricStatus, MonitoringConfig
from backend.engines.monitoring.calibration import evaluate_calibration
from backend.engines.monitoring.confidence import compute_predicted_class_confidence
from backend.engines.monitoring.monitor import ModelMonitor, detect_monitoring_capabilities
from backend.engines.monitoring.performance import evaluate_performance
from backend.engines.monitoring.silent_failures import detect_silent_failures
from sklearn import metrics


def contract(*, positive: int | str = 1, negative: int | str = 0) -> DataContract:
    return DataContract(
        monitoring_mode=MonitoringMode.FULL,
        numerical_features=["x"],
        record_id_column="id",
        probability_column="p",
        prediction_column="pred",
        ground_truth_column="actual",
        positive_label=positive,
        negative_label=negative,
    )


@pytest.mark.parametrize(
    "index",
    [
        [0, 1, 2, 3, 4],
        [10, 11, 12, 13, 14],
        [2, 4, 8, 10, 14],
        ["a", "b", "c", "d", "e"],
        [1, 1, 2, 2, 3],
    ],
)
def test_failure_source_positions_and_truncation(index: list[object]) -> None:
    df = pd.DataFrame(
        {
            "id": ["A", "B", "C", "D", "E"],
            "x": range(5),
            "p": [0.9, 0.1, 0.9, 0.1, 0.9],
            "pred": [1, 0, 1, 0, 1],
            "actual": [0, 1, None, 1, 0],
        },
        index=index,
    )
    original = df.copy(deep=True)
    out = detect_silent_failures(
        df, contract(), MonitoringConfig(min_labeled_samples=2, max_failure_records=2)
    )
    assert out.high_confidence_incorrect_count == 4
    assert out.false_positive_count == 2 and out.false_negative_count == 2
    assert out.labeled_eligible_records == 4
    assert out.high_confidence_labeled_records == 4
    assert out.high_confidence_error_rate == 1.0
    assert out.high_confidence_coverage == 1.0
    assert out.failure_records_truncated and out.omitted_failure_record_count == 2
    assert [(r.row_index, r.record_id, r.error_type) for r in out.top_failures] == [
        (0, "A", "false_positive"),
        (1, "B", "false_negative"),
    ]
    pd.testing.assert_frame_equal(df, original)


@pytest.mark.parametrize("limit,expected", [(1, 1), (4, 4), (5, 4)])
def test_failure_export_limit_preserves_totals(limit: int, expected: int) -> None:
    df = pd.DataFrame(
        {"id": list("ABCD"), "x": range(4), "p": [0.9] * 4, "pred": [1] * 4, "actual": [0] * 4}
    )
    out = detect_silent_failures(df, contract(), MonitoringConfig(max_failure_records=limit))
    assert len(out.top_failures) == expected
    assert out.high_confidence_incorrect_count == 4
    assert out.omitted_failure_record_count == 4 - expected


def test_confidence_exact_and_adjacent_thresholds() -> None:
    below = np.nextafter(0.9, 0.0)
    above = np.nextafter(0.9, 1.0)
    df = pd.DataFrame(
        {
            "id": list("ABCDEF"),
            "x": range(6),
            "p": [0.9, 0.1, below, above, 0.0, 1.0],
            "pred": [1, 0, 1, 1, 1, 0],
            "actual": [0, 1, 0, 0, 0, 1],
        }
    )
    conf = compute_predicted_class_confidence(df, contract()).confidence
    assert conf.iloc[0] == 0.9 and conf.iloc[1] == 0.9
    assert conf.iloc[2] < 0.9 < conf.iloc[3]
    assert conf.iloc[4] == conf.iloc[5] == 0.0
    out = detect_silent_failures(df, contract(), MonitoringConfig(high_confidence_threshold=0.9))
    assert out.high_confidence_incorrect_count == 3


@pytest.mark.parametrize("positive,negative", [(1, 0), (7, -3), ("yes", "no")])
def test_metrics_match_sklearn(positive: int | str, negative: int | str) -> None:
    y = np.array([0, 0, 0, 1, 1, 1])
    pred = np.array([0, 1, 0, 1, 0, 1])
    p = np.array([0.1, 0.7, 0.2, 0.9, 0.4, 0.8])
    labels = np.where(y == 1, positive, negative)
    predictions = np.where(pred == 1, positive, negative)
    df = pd.DataFrame(
        {"id": list("ABCDEF"), "x": range(6), "p": p, "pred": predictions, "actual": labels}
    )
    out, cm = evaluate_performance(
        df, contract(positive=positive, negative=negative), MonitoringConfig(min_labeled_samples=2)
    )
    assert cm is not None and cm.raw_matrix == [[2, 1], [1, 2]]
    expected = {
        "accuracy": metrics.accuracy_score(y, pred),
        "balanced_accuracy": metrics.balanced_accuracy_score(y, pred),
        "precision": metrics.precision_score(y, pred),
        "recall": metrics.recall_score(y, pred),
        "specificity": 2 / 3,
        "f1_score": metrics.f1_score(y, pred),
        "mcc": metrics.matthews_corrcoef(y, pred),
        "roc_auc": metrics.roc_auc_score(y, p),
        "average_precision": metrics.average_precision_score(y, p),
        "brier_score": metrics.brier_score_loss(y, p),
        "log_loss": metrics.log_loss(y, p),
    }
    for name, value in expected.items():
        assert getattr(out, name) == pytest.approx(value, abs=1e-12), name


def test_calibration_boundary_and_sparse_warning() -> None:
    df = pd.DataFrame(
        {
            "id": [str(i) for i in range(60)],
            "x": range(60),
            "p": [0.0] * 30 + [1.0] * 29 + [0.5],
            "pred": [0] * 30 + [1] * 30,
            "actual": [0] * 30 + [0] * 29 + [1],
        }
    )
    cfg = MonitoringConfig(calibration_bins=2, min_labeled_samples=2)
    out = evaluate_calibration(df, contract(), cfg)
    assert sum(item.count for item in out.bins) == 60
    assert [item.count for item in out.bins] == [30, 30]
    assert out.mce == pytest.approx(0.95)
    assert not any("sampling noise" in item for item in out.warnings)
    df.loc[59, "p"] = 0.0
    out_sparse = evaluate_calibration(df, contract(), cfg)
    assert [item.count for item in out_sparse.bins] == [31, 29]
    assert any("sampling noise" in item for item in out_sparse.warnings)


def test_unlabeled_and_quality_blocking_json() -> None:
    ref = pd.DataFrame(
        {"id": ["A", "B"], "x": [1, 2], "p": [0.1, 0.9], "pred": [0, 1], "actual": [0, 1]}
    )
    cur = ref.copy()
    cur["actual"] = np.nan
    report = ModelMonitor().evaluate(
        ref, cur, contract(), config=MonitoringConfig(min_output_samples=2, min_labeled_samples=2)
    )
    assert (
        report.current_performance is not None
        and report.current_performance.status == MetricStatus.UNAVAILABLE
    )
    assert report.current_silent_failures is not None
    assert report.current_silent_failures.high_confidence_error_rate is None
    json.dumps(report.to_json_dict(), allow_nan=False)
    cur.loc[1, "p"] = 1.2
    blocked = ModelMonitor().evaluate(ref, cur, contract())
    assert not blocked.validation_passed and blocked.current_performance is None


@pytest.mark.parametrize(
    ("ref_labels", "cur_labels", "ref_expected", "cur_expected"),
    [
        ([0, 1], [0, 1], True, True),
        ([0, 1], [None, None], True, False),
        ([None, None], [0, 1], False, True),
        ([None, None], [None, None], False, False),
        ([0, None], [0, 1], False, True),
        ([0, 1], [0, None], True, False),
    ],
)
def test_asymmetric_label_capabilities(
    ref_labels: list[int | None],
    cur_labels: list[int | None],
    ref_expected: bool,
    cur_expected: bool,
) -> None:
    base = pd.DataFrame(
        {"id": ["A", "B"], "x": [1, 2], "p": [0.1, 0.9], "pred": [0, 1], "actual": [0, 1]}
    )
    ref, cur = base.copy(), base.copy()
    ref["actual"], cur["actual"] = ref_labels, cur_labels
    cfg = MonitoringConfig(min_labeled_samples=2, min_output_samples=2)
    cap, _, _ = detect_monitoring_capabilities(ref, cur, contract(), cfg)
    assert cap.reference_labeled is ref_expected
    assert cap.current_labeled is cur_expected
    assert cap.can_compare_performance is (ref_expected and cur_expected)
    report = ModelMonitor().evaluate(ref, cur, contract(), config=cfg)
    assert report.validation_passed
    assert report.reference_performance is not None
    assert report.current_performance is not None
    expected_status = (
        MetricStatus.AVAILABLE
        if ref_expected
        else MetricStatus.INSUFFICIENT_DATA
        if any(value is not None for value in ref_labels)
        else MetricStatus.UNAVAILABLE
    )
    assert report.reference_performance.status == expected_status


@pytest.mark.parametrize("missing", ["pred", "p"])
def test_missing_required_output_blocks_monitoring(missing: str) -> None:
    base = pd.DataFrame(
        {"id": ["A", "B"], "x": [1, 2], "p": [0.1, 0.9], "pred": [0, 1], "actual": [0, 1]}
    )
    report = ModelMonitor().evaluate(base, base.drop(columns=missing), contract())
    assert not report.validation_passed
    assert report.current_performance is None
    assert report.metric_availability["current_performance"] == MetricStatus.BLOCKED_BY_QUALITY


def test_features_only_and_unlabeled_prediction_modes() -> None:
    base = pd.DataFrame({"id": ["A", "B"], "x": [1, 2], "p": [0.1, 0.9], "pred": [0, 1]})
    features = DataContract(monitoring_mode=MonitoringMode.FEATURES_ONLY, numerical_features=["x"])
    output = DataContract(
        monitoring_mode=MonitoringMode.FEATURES_AND_PREDICTIONS,
        numerical_features=["x"],
        prediction_column="pred",
        probability_column="p",
    )
    cfg = MonitoringConfig(min_output_samples=2)
    a = ModelMonitor().evaluate(base, base, features, config=cfg)
    b = ModelMonitor().evaluate(base, base, output, config=cfg)
    assert a.validation_passed and not a.capability.can_monitor_predictions
    assert a.current_performance is None
    assert b.validation_passed and b.capability.can_monitor_predictions
    assert (
        b.current_performance is not None
        and b.current_performance.status == MetricStatus.UNAVAILABLE
    )


@pytest.mark.parametrize(
    ("truth", "predictions", "probabilities"),
    [
        ([0] * 39 + [1], [0] * 39 + [1], [0.0] * 39 + [1.0]),
        ([0, 1] * 20, [1, 0] * 20, [1.0, 0.0] * 20),
        ([0, 1] * 20, [0] * 40, [0.1] * 40),
        ([0] * 40, [0] * 40, [0.0] * 40),
        ([1] * 40, [1] * 40, [1.0] * 40),
    ],
)
def test_metric_edge_populations(
    truth: list[int], predictions: list[int], probabilities: list[float]
) -> None:
    df = pd.DataFrame(
        {
            "id": [str(i) for i in range(40)],
            "x": range(40),
            "p": probabilities,
            "pred": predictions,
            "actual": truth,
        }
    )
    result, matrix = evaluate_performance(df, contract(), MonitoringConfig())
    assert matrix is not None and sum(sum(row) for row in matrix.raw_matrix) == 40
    assert result.accuracy == pytest.approx(metrics.accuracy_score(truth, predictions))
    assert result.brier_score == pytest.approx(metrics.brier_score_loss(truth, probabilities))
    assert result.log_loss is not None and np.isfinite(result.log_loss)
    if len(set(truth)) == 2:
        assert result.roc_auc == pytest.approx(metrics.roc_auc_score(truth, probabilities))
        assert result.average_precision == pytest.approx(
            metrics.average_precision_score(truth, probabilities)
        )
    else:
        assert result.roc_auc is None and result.average_precision is None
    if not any(predictions):
        assert result.precision is None


def test_zero_failure_export_limit_rejected() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        MonitoringConfig(max_failure_records=0)


def test_reordered_rows_keep_new_input_positions() -> None:
    df = pd.DataFrame(
        {"id": list("ABCD"), "x": range(4), "p": [0.9] * 4, "pred": [1] * 4, "actual": [0] * 4},
        index=[8, 8, 3, 2],
    )
    reordered = df.iloc[[3, 1, 0, 2]]
    out = detect_silent_failures(reordered, contract(), MonitoringConfig(max_failure_records=4))
    assert [(r.row_index, r.record_id) for r in out.top_failures] == [
        (0, "D"),
        (1, "B"),
        (2, "A"),
        (3, "C"),
    ]


def test_calibration_tied_max_gap_uses_first_bin_for_warning() -> None:
    df = pd.DataFrame(
        {
            "id": [str(i) for i in range(4)],
            "x": range(4),
            "p": [0.0, 0.0, 1.0, 1.0],
            "pred": [0, 0, 1, 1],
            "actual": [1, 1, 0, 0],
        }
    )
    out = evaluate_calibration(
        df, contract(), MonitoringConfig(calibration_bins=2, min_labeled_samples=2)
    )
    assert out.mce == 1.0 and out.ece == 1.0
    assert sum(item.count for item in out.bins) == 4
    assert any("bin 0" in warning for warning in out.warnings)
