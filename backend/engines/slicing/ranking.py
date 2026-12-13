"""Deterministic ranking of supported slices."""

from __future__ import annotations

from backend.app.schemas.slices import (
    RankedSlice,
    SliceConfig,
    SliceEvaluationResult,
    SliceRankingCriterion,
    SliceSupportStatus,
)


def _extract_score_and_reason(
    ev: SliceEvaluationResult,
    criterion: SliceRankingCriterion,
) -> tuple[float | None, float, str]:
    """Return ``(display_score, sort_key_score, reason)`` for a supported slice.

    ``sort_key_score`` is ordered so that **larger** values rank higher (worse).
    """
    cp = ev.current_performance
    rp = ev.reference_performance

    if criterion == SliceRankingCriterion.LOWEST_ACCURACY:
        if cp is None or cp.accuracy is None:
            return None, 0.0, ""
        return (
            cp.accuracy,
            -cp.accuracy,
            f"Current slice accuracy={cp.accuracy:.4f} (n={ev.current_labeled_records}).",
        )

    if criterion == SliceRankingCriterion.LOWEST_F1:
        if cp is None or cp.f1_score is None:
            return None, 0.0, ""
        return (
            cp.f1_score,
            -cp.f1_score,
            f"Current slice F1={cp.f1_score:.4f} (n={ev.current_labeled_records}).",
        )

    if criterion == SliceRankingCriterion.LARGEST_ACCURACY_DROP:
        if cp is None or rp is None or cp.accuracy is None or rp.accuracy is None:
            return None, 0.0, ""
        drop = rp.accuracy - cp.accuracy
        return (
            drop,
            drop,
            f"Accuracy dropped by {drop:.4f} (ref={rp.accuracy:.4f} -> cur={cp.accuracy:.4f}).",
        )

    if criterion == SliceRankingCriterion.LARGEST_F1_DROP:
        if cp is None or rp is None or cp.f1_score is None or rp.f1_score is None:
            return None, 0.0, ""
        drop = rp.f1_score - cp.f1_score
        return (
            drop,
            drop,
            f"F1 dropped by {drop:.4f} (ref={rp.f1_score:.4f} -> cur={cp.f1_score:.4f}).",
        )

    if criterion == SliceRankingCriterion.LARGEST_OVERALL_ACCURACY_GAP:
        if ev.overall_accuracy_gap is None:
            return None, 0.0, ""
        # Negative gap means slice is worse than overall batch
        deficit = -ev.overall_accuracy_gap
        return (
            ev.overall_accuracy_gap,
            deficit,
            f"Slice accuracy gap vs overall batch={ev.overall_accuracy_gap:+.4f}.",
        )

    if criterion == SliceRankingCriterion.LARGEST_COMPLEMENT_ACCURACY_GAP:
        if ev.complement_accuracy_gap is None:
            return None, 0.0, ""
        deficit = -ev.complement_accuracy_gap
        return (
            ev.complement_accuracy_gap,
            deficit,
            f"Slice accuracy gap vs complement={ev.complement_accuracy_gap:+.4f}.",
        )

    if criterion == SliceRankingCriterion.HIGHEST_HC_ERROR_RATE:
        sf = ev.current_silent_failures
        if sf is None or sf.high_confidence_error_rate is None:
            return None, 0.0, ""
        return (
            sf.high_confidence_error_rate,
            sf.high_confidence_error_rate,
            f"High-confidence error rate={sf.high_confidence_error_rate:.4f} "
            f"(hc_n={sf.high_confidence_labeled_records}).",
        )

    # HIGHEST_ERROR_CONTRIBUTION
    if ev.error_contribution_share is None:
        return None, 0.0, ""
    return (
        ev.error_contribution_share,
        ev.error_contribution_share,
        f"Slice accounts for {ev.error_contribution_share:.1%} of observed batch errors.",
    )


def rank_slices(
    evaluations: list[SliceEvaluationResult],
    config: SliceConfig,
    *,
    criterion: SliceRankingCriterion | None = None,
) -> list[RankedSlice]:
    """Deterministically rank supported slices by ``criterion``, excluding unsupported slices."""
    active_criterion = criterion or config.ranking_criterion
    candidates: list[tuple[float, int, str, float, str, SliceEvaluationResult]] = []

    for ev in evaluations:
        current_ok = (
            ev.current_total_records >= config.min_slice_records
            and ev.current_labeled_records >= config.min_labeled_slice_records
        )
        reference_ok = (
            ev.reference_total_records >= config.min_slice_records
            and ev.reference_labeled_records >= config.min_labeled_slice_records
        )
        class_ok = (
            ev.current_confusion_matrix is not None
            and ev.current_confusion_matrix.tp + ev.current_confusion_matrix.fn
            >= config.min_class_observations
            and ev.current_confusion_matrix.tn + ev.current_confusion_matrix.fp
            >= config.min_class_observations
        )
        if not current_ok or ev.support_status == SliceSupportStatus.INVALID_INPUT:
            continue
        if (
            active_criterion
            in (
                SliceRankingCriterion.LARGEST_ACCURACY_DROP,
                SliceRankingCriterion.LARGEST_F1_DROP,
            )
            and not reference_ok
        ):
            continue
        if (
            active_criterion
            in (
                SliceRankingCriterion.LOWEST_F1,
                SliceRankingCriterion.LARGEST_F1_DROP,
            )
            and not class_ok
        ):
            continue
        if active_criterion == SliceRankingCriterion.HIGHEST_HC_ERROR_RATE and (
            ev.current_silent_failures is None
            or ev.current_silent_failures.high_confidence_labeled_records
            < config.min_labeled_slice_records
        ):
            continue
        display_score, sort_score, reason = _extract_score_and_reason(ev, active_criterion)
        if display_score is None:
            continue
        candidates.append(
            (
                -sort_score,
                -ev.current_labeled_records,
                ev.slice_def.slice_id,
                display_score,
                reason,
                ev,
            )
        )

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    bounded = candidates[: config.max_ranked_slices]

    return [
        RankedSlice(
            rank=idx,
            slice_id=ev.slice_def.slice_id,
            slice_name=ev.slice_def.name,
            criterion=active_criterion,
            score=float(display_score),
            reason=reason,
            evaluation=ev,
        )
        for idx, (_, _, _, display_score, reason, ev) in enumerate(bounded, start=1)
    ]
