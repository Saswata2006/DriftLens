import type { HistoryPoint, MonitoringRunDetail } from "@/lib/schemas/api";

export type HistoricalMetricKey =
  | "accuracy"
  | "f1_score"
  | "roc_auc"
  | "ece"
  | "high_confidence_error_rate"
  | "drift_share"
  | "current_label_coverage_pct";

export interface HistoricalMetricMeta {
  key: HistoricalMetricKey;
  label: string;
  unit: "percent" | "score" | "probability" | "percent_already";
  yAxisTitle: string;
  range?: [number, number];
  higherIsBetter: boolean | null;
  description: string;
}

export const HISTORICAL_METRICS_META: Record<HistoricalMetricKey, HistoricalMetricMeta> = {
  accuracy: {
    key: "accuracy",
    label: "Accuracy",
    unit: "percent",
    yAxisTitle: "Accuracy (%)",
    range: [0, 105],
    higherIsBetter: true,
    description: "Classification accuracy evaluated on available labeled records.",
  },
  f1_score: {
    key: "f1_score",
    label: "F1 Score",
    unit: "score",
    yAxisTitle: "F1 Score [0, 1]",
    range: [0, 1.05],
    higherIsBetter: true,
    description: "Harmonic mean of precision and recall on supplied predictions.",
  },
  roc_auc: {
    key: "roc_auc",
    label: "ROC-AUC",
    unit: "score",
    yAxisTitle: "ROC-AUC [0, 1]",
    range: [0, 1.05],
    higherIsBetter: true,
    description: "Area under the ROC curve using positive-class probabilities.",
  },
  ece: {
    key: "ece",
    label: "Expected Calibration Error (ECE)",
    unit: "probability",
    yAxisTitle: "ECE (Probability Scale)",
    higherIsBetter: false,
    description: "Sample-weighted mean calibration gap across fixed [0, 1] bins (lower is better).",
  },
  high_confidence_error_rate: {
    key: "high_confidence_error_rate",
    label: "High-Confidence Error Rate",
    unit: "percent",
    yAxisTitle: "HC Error Rate (%)",
    range: [0, 105],
    higherIsBetter: false,
    description: "Confirmed error rate among predictions exceeding the configured confidence threshold.",
  },
  drift_share: {
    key: "drift_share",
    label: "Input Drift Share",
    unit: "percent",
    yAxisTitle: "Drifted Feature Share (%)",
    range: [0, 105],
    higherIsBetter: false,
    description: "Proportion of evaluated input features flagged with statistical or practical drift.",
  },
  current_label_coverage_pct: {
    key: "current_label_coverage_pct",
    label: "Label Coverage",
    unit: "percent_already",
    yAxisTitle: "Label Coverage (%)",
    range: [0, 105],
    higherIsBetter: null,
    description: "Percentage of current records with non-missing ground-truth labels.",
  },
};

export interface ComparabilitySignals {
  hasVersionWarning: boolean;
  hasReferenceFingerprintWarning: boolean;
  hasContractWarning: boolean;
  hasConfigWarning: boolean;
  hasCoverageWarning: boolean;
  hasUnpartitionableDifference: boolean;
  anyWarning: boolean;
}

export function parseComparabilityWarnings(warnings: string[]): ComparabilitySignals {
  const lower = warnings.map((w) => w.toLowerCase());
  const hasVersionWarning = lower.some((w) => w.includes("model version"));
  const hasReferenceFingerprintWarning = lower.some((w) =>
    w.includes("reference dataset fingerprint")
  );
  const hasContractWarning = lower.some((w) => w.includes("data contract"));
  const hasConfigWarning = lower.some((w) => w.includes("configuration"));
  const hasCoverageWarning = lower.some((w) => w.includes("label coverage"));
  const hasUnpartitionableDifference = hasContractWarning || hasConfigWarning;

  return {
    hasVersionWarning,
    hasReferenceFingerprintWarning,
    hasContractWarning,
    hasConfigWarning,
    hasCoverageWarning,
    hasUnpartitionableDifference,
    anyWarning: warnings.length > 0,
  };
}

export interface PartitionedSeriesPoint {
  point: HistoryPoint | null;
  xLabel: string | null;
  yValue: number | null;
}

export interface PartitionedHistorySeries {
  seriesKey: string;
  label: string;
  versionId: string;
  versionLabel: string;
  referenceFingerprint: string;
  points: HistoryPoint[];
  canConnectLines: boolean;
}

export interface PartitionedHistoryResult {
  orderedPoints: HistoryPoint[];
  series: PartitionedHistorySeries[];
  signals: ComparabilitySignals;
  canConnectAcrossSeries: boolean;
  partitionExplanation: string;
}

export function sortHistoryChronologically(points: HistoryPoint[]): HistoryPoint[] {
  return [...points].sort((a, b) => {
    const timeDiff =
      new Date(a.execution_timestamp).getTime() -
      new Date(b.execution_timestamp).getTime();
    if (!Number.isNaN(timeDiff) && timeDiff !== 0) return timeDiff;
    return a.run_id.localeCompare(b.run_id);
  });
}

/**
 * Partition historical runs into comparable series based on explicit run metadata
 * (`version_id` and `reference_fingerprint`) and backend comparability warnings.
 *
 * When backend warnings indicate different data contracts or monitoring/drift
 * configurations (whose per-run hashes are omitted from HistoryPoint), lines
 * are forced into disconnected markers to avoid fabricating a homogeneous trend.
 */
export function partitionHistoryPoints(
  points: HistoryPoint[],
  warnings: string[]
): PartitionedHistoryResult {
  const ordered = sortHistoryChronologically(points);
  const signals = parseComparabilityWarnings(warnings);

  const grouped = new Map<string, HistoryPoint[]>();
  for (const pt of ordered) {
    const key = `${pt.version_id}::${pt.reference_fingerprint}`;
    const bucket = grouped.get(key);
    if (bucket) {
      bucket.push(pt);
    } else {
      grouped.set(key, [pt]);
    }
  }

  const seriesList: PartitionedHistorySeries[] = [];
  for (const [seriesKey, bucket] of grouped.entries()) {
    const first = bucket[0];
    const verDisplay = first.version ? `v${first.version}` : first.version_id;
    const fpShort = first.reference_fingerprint.slice(0, 8);
    const canConnect =
      !signals.hasUnpartitionableDifference && bucket.length > 1;

    seriesList.push({
      seriesKey,
      label: `${verDisplay} · ref:${fpShort}`,
      versionId: first.version_id,
      versionLabel: verDisplay,
      referenceFingerprint: first.reference_fingerprint,
      points: bucket,
      canConnectLines: canConnect,
    });
  }

  let partitionExplanation =
    "All displayed runs share the same model version, reference fingerprint, contract, and configuration.";
  if (ordered.length <= 1) {
    partitionExplanation =
      "Single or empty monitoring observation available; displayed as discrete marker(s) without extrapolating a trend.";
  } else if (signals.hasUnpartitionableDifference) {
    partitionExplanation =
      "Incompatible data contracts or monitoring/drift configurations detected across this history slice. Because per-run contract/config digests are not exposed on HistoryPoint, trend lines are disconnected.";
  } else if (seriesList.length > 1) {
    partitionExplanation = `Runs partitioned into ${seriesList.length} separate series by (version_id, reference_fingerprint) so incompatible baselines are never connected.`;
  } else if (signals.hasCoverageWarning) {
    partitionExplanation =
      "Label coverage varies >= 15 pp across runs within the same baseline; trend lines automatically break across large coverage jumps.";
  }

  return {
    orderedPoints: ordered,
    series: seriesList,
    signals,
    canConnectAcrossSeries:
      !signals.hasUnpartitionableDifference && seriesList.length <= 1 && ordered.length > 1,
    partitionExplanation,
  };
}

/**
 * Extract plotting coordinates `(x, y)` for one metric inside a compatible series,
 * preserving `null` values (never coercing to zero) and breaking lines across
 * substantial label-coverage discontinuities (>= 15 percentage points).
 */
export function buildSeriesPlotArrays(
  series: PartitionedHistorySeries,
  metricKey: HistoricalMetricKey
): {
  x: Array<string | null>;
  y: Array<number | null>;
  customdata: Array<HistoryPoint | null>;
} {
  const meta = HISTORICAL_METRICS_META[metricKey];
  const x: Array<string | null> = [];
  const y: Array<number | null> = [];
  const customdata: Array<HistoryPoint | null> = [];

  for (let idx = 0; idx < series.points.length; idx++) {
    const pt = series.points[idx];
    if (idx > 0 && metricKey !== "current_label_coverage_pct") {
      const prevCov = series.points[idx - 1].current_label_coverage_pct;
      const curCov = pt.current_label_coverage_pct;
      if (
        prevCov !== null &&
        prevCov !== undefined &&
        curCov !== null &&
        curCov !== undefined &&
        Math.abs(curCov - prevCov) >= 15.0
      ) {
        x.push(null);
        y.push(null);
        customdata.push(null);
      }
    }

    const raw = pt[metricKey];
    let plotted: number | null = null;
    if (typeof raw === "number" && Number.isFinite(raw)) {
      plotted = meta.unit === "percent" ? raw * 100 : raw;
    }

    // Disambiguate identical timestamps cleanly with short run_id suffix if needed
    x.push(pt.execution_timestamp);
    y.push(plotted);
    customdata.push(pt);
  }

  return { x, y, customdata };
}

function sanitizeFilenameSegment(raw: string): string {
  const cleaned = raw.replace(/[^a-zA-Z0-9._-]/g, "_").replace(/^_+|_+$/g, "");
  return cleaned || "unknown";
}

export function buildReportExportFilename(meta: {
  model_id: string;
  version_id: string;
  run_id: string;
}): string {
  const model = sanitizeFilenameSegment(meta.model_id);
  const version = sanitizeFilenameSegment(meta.version_id);
  const run = sanitizeFilenameSegment(meta.run_id);
  return `driftlens-report-${model}-${version}-${run}.json`;
}

/**
 * Serialize a persisted MonitoringRunDetail to strict JSON while enforcing
 * defense-in-depth removal of record identifiers and preserving null metrics,
 * schema version, configs, and authoritative severity counts.
 */
export function serializeSanitizedRunReport(detail: MonitoringRunDetail): string {
  const cloned = JSON.parse(JSON.stringify(detail)) as MonitoringRunDetail;

  const stripFailureIds = (
    failures: Array<{ record_id?: string | null }> | undefined
  ) => {
    if (!failures) return;
    for (const rec of failures) {
      if ("record_id" in rec) {
        rec.record_id = null;
      }
    }
  };

  stripFailureIds(cloned.report.model_monitoring.reference_silent_failures?.top_failures);
  stripFailureIds(cloned.report.model_monitoring.current_silent_failures?.top_failures);

  if (cloned.report.slice_analysis) {
    for (const ev of cloned.report.slice_analysis.all_evaluations) {
      stripFailureIds(ev.current_silent_failures?.top_failures);
    }
    for (const rs of cloned.report.slice_analysis.ranked_slices) {
      stripFailureIds(rs.evaluation.current_silent_failures?.top_failures);
    }
  }

  return JSON.stringify(cloned, null, 2);
}

export function triggerJsonDownload(filename: string, content: string): void {
  const blob = new Blob([content], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  try {
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.style.display = "none";
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
  } finally {
    URL.revokeObjectURL(url);
  }
}
