import { UNAVAILABLE_LABEL, formatNumber, formatPercent, formatScientific } from "@/lib/formatters/metrics";
import type {
  ConfusionMatrixResult,
  DriftSeverity,
  DriftStatus,
  FeatureDriftResult,
  RankedSlice,
  SliceEvaluationResult,
  SliceRankingCriterion,
  SliceSupportStatus,
} from "@/lib/schemas/api";

export const NUMERICAL_ONLY_METRICS = new Set([
  "ks_statistic",
  "ks_p_value",
  "wasserstein_distance",
  "normalized_wasserstein",
  "effective_bins",
  "out_of_range_low_count",
  "out_of_range_high_count",
  "is_constant_reference",
]);

export const CATEGORICAL_ONLY_METRICS = new Set([
  "chi2_statistic",
  "chi2_p_value",
  "chi2_assumptions_met",
  "category_count",
  "unseen_categories",
  "unseen_category_count",
  "unseen_category_frequency",
  "disappeared_categories",
  "rare_categories",
]);

export function getFeatureMetricNumber(
  feature: FeatureDriftResult,
  key: string
): number | null {
  if (feature.feature_type === "numerical" && CATEGORICAL_ONLY_METRICS.has(key)) {
    return null;
  }
  if (feature.feature_type === "categorical" && NUMERICAL_ONLY_METRICS.has(key)) {
    return null;
  }
  const val = feature.metrics[key];
  return typeof val === "number" && Number.isFinite(val) ? val : null;
}

export function formatPValue(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return UNAVAILABLE_LABEL;
  }
  if (value === 0) return "0.00e+0";
  if (value < 0.001) return formatScientific(value, 2);
  return formatNumber(value, 4);
}

export const DRIFT_SEVERITY_RANK: Record<DriftSeverity, number> = {
  high: 4,
  moderate: 3,
  low: 2,
  unknown: 1,
  none: 0,
};

export const DRIFT_STATUS_LABEL: Record<DriftStatus, string> = {
  stable: "Stable",
  moderate_drift: "Moderate Drift",
  significant_drift: "Significant Drift",
  insufficient_data: "Insufficient Data",
  unavailable: "Unavailable",
};

export const SLICE_SUPPORT_LABELS: Record<
  SliceSupportStatus,
  { label: string; isSupported: boolean; tone: "healthy" | "warning" | "critical" | "unavailable" }
> = {
  supported: { label: "Supported", isSupported: true, tone: "healthy" },
  insufficient_reference_support: {
    label: "Insufficient Ref Support",
    isSupported: false,
    tone: "unavailable",
  },
  insufficient_current_support: {
    label: "Insufficient Cur Support",
    isSupported: false,
    tone: "unavailable",
  },
  insufficient_ground_truth: {
    label: "Insufficient Labels",
    isSupported: false,
    tone: "warning",
  },
  insufficient_class_support: {
    label: "Insufficient Class Support",
    isSupported: false,
    tone: "warning",
  },
  invalid_input: {
    label: "Invalid Input",
    isSupported: false,
    tone: "critical",
  },
};

export interface ConfusionCellDisplay {
  rowLabel: string;
  colLabel: string;
  count: number;
  normalized: number | null;
  displayValue: string;
  role: "TN" | "FP" | "FN" | "TP";
}

/**
 * Extract 2x2 matrix cells in audited row-major order:
 * Row 0 (Actual Negative): [TN, FP]
 * Row 1 (Actual Positive): [FN, TP]
 */
export function buildConfusionMatrixCells(
  cm: ConfusionMatrixResult,
  viewMode: "counts" | "normalized"
): ConfusionCellDisplay[][] {
  const negLabel = String(cm.labels[0] ?? "0");
  const posLabel = String(cm.labels[1] ?? "1");

  const rawTN = cm.raw_matrix[0]?.[0] ?? cm.tn;
  const rawFP = cm.raw_matrix[0]?.[1] ?? cm.fp;
  const rawFN = cm.raw_matrix[1]?.[0] ?? cm.fn;
  const rawTP = cm.raw_matrix[1]?.[1] ?? cm.tp;

  const normTN = cm.normalized_matrix[0]?.[0] ?? null;
  const normFP = cm.normalized_matrix[0]?.[1] ?? null;
  const normFN = cm.normalized_matrix[1]?.[0] ?? null;
  const normTP = cm.normalized_matrix[1]?.[1] ?? null;

  const fmtCell = (count: number, norm: number | null) =>
    viewMode === "counts"
      ? count.toLocaleString("en-US")
      : norm === null || !Number.isFinite(norm)
        ? UNAVAILABLE_LABEL
        : formatPercent(norm, { decimals: 1 });

  return [
    [
      {
        rowLabel: `Actual ${negLabel}`,
        colLabel: `Pred ${negLabel}`,
        count: rawTN,
        normalized: normTN,
        displayValue: fmtCell(rawTN, normTN),
        role: "TN",
      },
      {
        rowLabel: `Actual ${negLabel}`,
        colLabel: `Pred ${posLabel}`,
        count: rawFP,
        normalized: normFP,
        displayValue: fmtCell(rawFP, normFP),
        role: "FP",
      },
    ],
    [
      {
        rowLabel: `Actual ${posLabel}`,
        colLabel: `Pred ${negLabel}`,
        count: rawFN,
        normalized: normFN,
        displayValue: fmtCell(rawFN, normFN),
        role: "FN",
      },
      {
        rowLabel: `Actual ${posLabel}`,
        colLabel: `Pred ${posLabel}`,
        count: rawTP,
        normalized: normTP,
        displayValue: fmtCell(rawTP, normTP),
        role: "TP",
      },
    ],
  ];
}

export const SLICE_CRITERIA_META: Record<
  SliceRankingCriterion,
  { label: string; description: string }
> = {
  lowest_accuracy: {
    label: "Lowest Current Accuracy",
    description: "Supported slices ordered by lowest current batch accuracy.",
  },
  lowest_f1: {
    label: "Lowest Current F1",
    description: "Supported slices ordered by lowest current batch F1-score.",
  },
  largest_accuracy_drop: {
    label: "Largest Accuracy Drop",
    description: "Supported slices with largest negative current-minus-reference accuracy delta.",
  },
  largest_f1_drop: {
    label: "Largest F1 Drop",
    description: "Supported slices with largest negative current-minus-reference F1 delta.",
  },
  largest_overall_accuracy_gap: {
    label: "Largest Overall Accuracy Gap",
    description: "Supported slices trailing the current batch overall accuracy.",
  },
  largest_complement_accuracy_gap: {
    label: "Largest Complement Accuracy Gap",
    description: "Supported slices trailing the complement (rest-of-batch) accuracy.",
  },
  highest_hc_error_rate: {
    label: "Highest High-Confidence Error Rate",
    description: "Slices with sufficient high-confidence predictions and highest confirmed error rate.",
  },
  highest_error_contribution: {
    label: "Highest Batch Error Contribution",
    description: "Supported slices accounting for the largest share of observed current errors.",
  },
};

export interface SortedSliceEntry {
  rank: number | null;
  evaluation: SliceEvaluationResult;
  score: number | null;
  reason: string;
  eligible: boolean;
}

export interface SliceRankingThresholdConfig {
  min_slice_records?: number;
  min_labeled_slice_records?: number;
  min_class_observations?: number;
}

export function sortSlicesByCriterion(
  allEvaluations: SliceEvaluationResult[],
  criterion: SliceRankingCriterion,
  backendRanked: RankedSlice[],
  backendCriterion?: SliceRankingCriterion,
  sliceConfig?: Record<string, unknown> | SliceRankingThresholdConfig
): { entries: SortedSliceEntry[]; source: "backend_ranked" | "client_sorted" } {
  const minSliceRecords =
    typeof sliceConfig?.min_slice_records === "number"
      ? sliceConfig.min_slice_records
      : 50;
  const minLabeledRecords =
    typeof sliceConfig?.min_labeled_slice_records === "number"
      ? sliceConfig.min_labeled_slice_records
      : 50;
  const minClassObs =
    typeof sliceConfig?.min_class_observations === "number"
      ? sliceConfig.min_class_observations
      : 10;

  if (backendCriterion === criterion && backendRanked.length > 0) {
    const rankedMap = new Map(backendRanked.map((r) => [r.slice_id, r]));
    const rankedEntries: SortedSliceEntry[] = backendRanked.map((r) => ({
      rank: r.rank,
      evaluation: r.evaluation,
      score: r.score,
      reason: r.reason,
      eligible: true,
    }));
    const remaining: SortedSliceEntry[] = allEvaluations
      .filter((ev) => !rankedMap.has(ev.slice_def.slice_id))
      .map((ev) => ({
        rank: null,
        evaluation: ev,
        score: null,
        reason:
          ev.support_status === "supported"
            ? "Outside backend top-K ranked cap"
            : `Ineligible (${SLICE_SUPPORT_LABELS[ev.support_status].label})`,
        eligible: false,
      }));
    return {
      entries: [...rankedEntries, ...remaining],
      source: "backend_ranked",
    };
  }

  const getScore = (
    ev: SliceEvaluationResult
  ): { score: number; sortKey: number; reason: string } | null => {
    const currentOk =
      ev.current_total_records >= minSliceRecords &&
      ev.current_labeled_records >= minLabeledRecords;
    const referenceOk =
      ev.reference_total_records >= minSliceRecords &&
      ev.reference_labeled_records >= minLabeledRecords;
    const cm = ev.current_confusion_matrix;
    const classOk =
      cm !== null &&
      cm !== undefined &&
      cm.tp + cm.fn >= minClassObs &&
      cm.tn + cm.fp >= minClassObs;

    if (!currentOk || ev.support_status === "invalid_input") {
      return null;
    }

    const curAcc = ev.current_performance?.accuracy ?? null;
    const refAcc = ev.reference_performance?.accuracy ?? null;
    const curF1 = ev.current_performance?.f1_score ?? null;
    const refF1 = ev.reference_performance?.f1_score ?? null;

    switch (criterion) {
      case "lowest_accuracy":
        if (curAcc === null) return null;
        return {
          score: curAcc,
          sortKey: curAcc,
          reason: `Current accuracy ${formatPercent(curAcc, { decimals: 2 })}`,
        };
      case "lowest_f1":
        if (!classOk || curF1 === null) return null;
        return {
          score: curF1,
          sortKey: curF1,
          reason: `Current F1 ${formatNumber(curF1, 4)}`,
        };
      case "largest_accuracy_drop": {
        if (!referenceOk || curAcc === null || refAcc === null) return null;
        const delta = curAcc - refAcc;
        return {
          score: delta,
          sortKey: delta,
          reason: `Accuracy change ${(delta * 100).toFixed(2)} pp`,
        };
      }
      case "largest_f1_drop": {
        if (!referenceOk || !classOk || curF1 === null || refF1 === null) {
          return null;
        }
        const delta = curF1 - refF1;
        return {
          score: delta,
          sortKey: delta,
          reason: `F1 change ${delta >= 0 ? "+" : ""}${delta.toFixed(4)}`,
        };
      }
      case "largest_overall_accuracy_gap":
        if (ev.overall_accuracy_gap === null || ev.overall_accuracy_gap === undefined) {
          return null;
        }
        return {
          score: ev.overall_accuracy_gap,
          sortKey: ev.overall_accuracy_gap,
          reason: `Overall accuracy gap ${(ev.overall_accuracy_gap * 100).toFixed(2)} pp`,
        };
      case "largest_complement_accuracy_gap":
        if (
          ev.complement_accuracy_gap === null ||
          ev.complement_accuracy_gap === undefined
        ) {
          return null;
        }
        return {
          score: ev.complement_accuracy_gap,
          sortKey: ev.complement_accuracy_gap,
          reason: `Complement accuracy gap ${(ev.complement_accuracy_gap * 100).toFixed(2)} pp`,
        };
      case "highest_hc_error_rate": {
        const sf = ev.current_silent_failures;
        if (
          !sf ||
          sf.high_confidence_labeled_records < minLabeledRecords ||
          sf.high_confidence_error_rate === null ||
          sf.high_confidence_error_rate === undefined
        ) {
          return null;
        }
        return {
          score: sf.high_confidence_error_rate,
          sortKey: -sf.high_confidence_error_rate,
          reason: `HC error rate ${formatPercent(sf.high_confidence_error_rate, { decimals: 2 })} (${sf.high_confidence_incorrect_count}/${sf.high_confidence_labeled_records})`,
        };
      }
      case "highest_error_contribution":
        if (
          ev.error_contribution_share === null ||
          ev.error_contribution_share === undefined
        ) {
          return null;
        }
        return {
          score: ev.error_contribution_share,
          sortKey: -ev.error_contribution_share,
          reason: `Batch error contribution ${formatPercent(ev.error_contribution_share, { decimals: 2 })}`,
        };
    }
  };

  const eligible: Array<{ ev: SliceEvaluationResult; score: number; sortKey: number; reason: string }> =
    [];
  const ineligible: SortedSliceEntry[] = [];

  for (const ev of allEvaluations) {
    const res = getScore(ev);
    if (res) {
      eligible.push({ ev, ...res });
    } else {
      ineligible.push({
        rank: null,
        evaluation: ev,
        score: null,
        reason: `Ineligible for ${criterion} (${SLICE_SUPPORT_LABELS[ev.support_status].label})`,
        eligible: false,
      });
    }
  }

  eligible.sort((a, b) => {
    if (a.sortKey !== b.sortKey) return a.sortKey - b.sortKey;
    if (b.ev.current_labeled_records !== a.ev.current_labeled_records) {
      return b.ev.current_labeled_records - a.ev.current_labeled_records;
    }
    return a.ev.slice_def.slice_id.localeCompare(b.ev.slice_def.slice_id);
  });

  const rankedEligible: SortedSliceEntry[] = eligible.map((item, index) => ({
    rank: index + 1,
    evaluation: item.ev,
    score: item.score,
    reason: item.reason,
    eligible: true,
  }));

  return {
    entries: [...rankedEligible, ...ineligible],
    source: "client_sorted",
  };
}
