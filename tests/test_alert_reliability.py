"""Evidence requirements for elevated classification alert severity."""

from backend.app.schemas.monitoring import ConfusionMatrixResult
from backend.engines.alerts.rules import _accuracy_drop_supported, _f1_drop_supported


def _cm(tn: int, fp: int, fn: int, tp: int) -> ConfusionMatrixResult:
    neg = tn + fp
    pos = fn + tp
    return ConfusionMatrixResult(
        labels=[0, 1],
        eligible_count=neg + pos,
        tn=tn,
        fp=fp,
        fn=fn,
        tp=tp,
        raw_matrix=[[tn, fp], [fn, tp]],
        normalized_matrix=[
            [tn / neg if neg else None, fp / neg if neg else None],
            [fn / pos if pos else None, tp / pos if pos else None],
        ],
    )


def test_accuracy_evidence_needs_separated_independent_intervals() -> None:
    reference = _cm(40, 10, 10, 40)
    assert _accuracy_drop_supported(reference, _cm(25, 25, 25, 25))
    assert not _accuracy_drop_supported(reference, _cm(38, 12, 12, 38))
    assert not _accuracy_drop_supported(reference, None)


def test_f1_evidence_can_detect_failure_with_unchanged_accuracy() -> None:
    reference = _cm(40, 10, 10, 40)
    current = _cm(70, 0, 20, 10)
    assert not _accuracy_drop_supported(reference, current)
    assert _f1_drop_supported(reference, current)


def test_f1_evidence_rejects_sparse_or_undefined_classes() -> None:
    reference = _cm(40, 10, 10, 40)
    assert not _f1_drop_supported(reference, reference)
    assert not _f1_drop_supported(reference, _cm(96, 0, 3, 1))
    assert not _f1_drop_supported(reference, _cm(100, 0, 0, 0))
    assert not _f1_drop_supported(None, reference)
