"use client";

import React, { useMemo } from "react";
import type { PlotlyTrace } from "plotly.js-dist-min";
import { Info } from "lucide-react";
import {
  AnalyticalAvailabilityPanel,
  ConfusionMatrix,
  EvidenceDetails,
  MetricComparisonTable,
  MetricDefinitionTooltip,
  ScientificChart,
} from "@/components/charts";
import { RunWorkspaceShell } from "@/components/monitoring/RunWorkspaceShell";
import { MetricCard } from "@/components/shared/MetricCard";
import { MetricDelta } from "@/components/shared/MetricDelta";
import { SectionCard } from "@/components/shared/SectionCard";
import { getChartPalette } from "@/lib/charts/theme";
import {
  formatInteger,
  formatNumber,
  formatPercent,
} from "@/lib/formatters/metrics";
import type { MonitoringRunDetail } from "@/lib/schemas/api";
import { useTheme } from "@/providers/ThemeProvider";

const UNIT_INTERVAL_METRICS = [
  { key: "accuracy", label: "Accuracy" },
  { key: "balanced_accuracy", label: "Balanced Acc" },
  { key: "precision", label: "Precision" },
  { key: "recall", label: "Recall" },
  { key: "specificity", label: "Specificity" },
  { key: "f1_score", label: "F1" },
  { key: "roc_auc", label: "ROC-AUC" },
  { key: "average_precision", label: "Avg Precision" },
];

const LOSS_AND_CALIBRATION_METRICS = [
  { key: "brier_score", label: "Brier Score" },
  { key: "log_loss", label: "Log Loss" },
  { key: "ece", label: "ECE" },
  { key: "mce", label: "MCE" },
  { key: "mcc", label: "MCC [-1, 1]" },
];

function PerformanceContent({ run }: { run: MonitoringRunDetail }) {
  const { theme } = useTheme();
  const colors = getChartPalette(theme);
  const mm = run.report.model_monitoring;
  const refPerf = mm.reference_performance;
  const curPerf = mm.current_performance;
  const comparison = mm.performance_comparison;
  const comparisons = useMemo(
    () => comparison?.comparisons ?? [],
    [comparison]
  );

  const compMap = useMemo(
    () => new Map(comparisons.map((c) => [c.metric_name, c])),
    [comparisons]
  );

  const rateTraces: PlotlyTrace[] = useMemo(() => {
    const populated = UNIT_INTERVAL_METRICS.filter((m) => {
      const c = compMap.get(m.key);
      const refVal =
        c?.reference_value ??
        (refPerf?.[m.key as keyof typeof refPerf] as number | null | undefined);
      const curVal =
        c?.current_value ??
        (curPerf?.[m.key as keyof typeof curPerf] as number | null | undefined);
      return refVal != null || curVal != null;
    });

    if (populated.length === 0) return [];

    return [
      {
        type: "bar",
        name: "Reference",
        x: populated.map((m) => m.label),
        y: populated.map((m) => {
          const c = compMap.get(m.key);
          return (
            c?.reference_value ??
            (refPerf?.[m.key as keyof typeof refPerf] as number | null | undefined) ??
            null
          );
        }),
        marker: { color: colors.reference },
      },
      {
        type: "bar",
        name: "Current",
        x: populated.map((m) => m.label),
        y: populated.map((m) => {
          const c = compMap.get(m.key);
          return (
            c?.current_value ??
            (curPerf?.[m.key as keyof typeof curPerf] as number | null | undefined) ??
            null
          );
        }),
        marker: { color: colors.currentSeries },
      },
    ];
  }, [compMap, refPerf, curPerf, colors]);

  const lossTraces: PlotlyTrace[] = useMemo(() => {
    const populated = LOSS_AND_CALIBRATION_METRICS.filter((m) => {
      const c = compMap.get(m.key);
      const refVal =
        c?.reference_value ??
        (refPerf?.[m.key as keyof typeof refPerf] as number | null | undefined);
      const curVal =
        c?.current_value ??
        (curPerf?.[m.key as keyof typeof curPerf] as number | null | undefined);
      return refVal != null || curVal != null;
    });

    if (populated.length === 0) return [];

    return [
      {
        type: "bar",
        name: "Reference",
        x: populated.map((m) => m.label),
        y: populated.map((m) => {
          const c = compMap.get(m.key);
          return (
            c?.reference_value ??
            (refPerf?.[m.key as keyof typeof refPerf] as number | null | undefined) ??
            null
          );
        }),
        marker: { color: colors.reference },
      },
      {
        type: "bar",
        name: "Current",
        x: populated.map((m) => m.label),
        y: populated.map((m) => {
          const c = compMap.get(m.key);
          return (
            c?.current_value ??
            (curPerf?.[m.key as keyof typeof curPerf] as number | null | undefined) ??
            null
          );
        }),
        marker: { color: colors.high },
      },
    ];
  }, [compMap, refPerf, curPerf, colors]);

  const accComp = compMap.get("accuracy");
  const accDeltaPp =
    accComp?.absolute_change != null ? accComp.absolute_change * 100 : null;
  const f1Comp = compMap.get("f1_score");

  const rateTableAlt = (
    <MetricComparisonTable
      comparisons={comparisons.filter((c) =>
        UNIT_INTERVAL_METRICS.some((m) => m.key === c.metric_name)
      )}
    />
  );

  const lossTableAlt = (
    <MetricComparisonTable
      comparisons={comparisons.filter((c) =>
        LOSS_AND_CALIBRATION_METRICS.some((m) => m.key === c.metric_name)
      )}
    />
  );

  const unavailReasonsList = Object.entries(
    curPerf?.unavailable_reasons ?? {}
  ).map(([k, v]) => `${k}: ${v}`);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Monitoring Capability"
          value={mm.capability.mode}
          subtext={`Compare ref vs cur: ${mm.capability.can_compare_performance ? "Enabled" : "Disabled"}`}
        />
        <MetricCard
          label="Reference / Current Accuracy"
          value={
            curPerf?.accuracy != null
              ? formatPercent(curPerf.accuracy, { decimals: 2 })
              : null
          }
          unavailableReason={
            curPerf?.unavailable_reasons?.accuracy ??
            "Ground truth labels unavailable for accuracy"
          }
          delta={
            accDeltaPp !== null ? (
              <MetricDelta value={accDeltaPp} unit="pp" higherIsBetter />
            ) : undefined
          }
          subtext={
            refPerf?.accuracy != null
              ? `Ref: ${formatPercent(refPerf.accuracy, { decimals: 2 })} · Eligible: ${formatInteger(curPerf?.eligible_count ?? 0)}`
              : "Reference accuracy unavailable"
          }
        />
        <MetricCard
          label="Reference / Current F1"
          value={
            curPerf?.f1_score != null ? formatNumber(curPerf.f1_score, 4) : null
          }
          unavailableReason={
            curPerf?.unavailable_reasons?.f1_score ??
            "Ground truth labels unavailable for F1"
          }
          delta={
            f1Comp?.absolute_change != null ? (
              <MetricDelta
                value={f1Comp.absolute_change}
                unit="decimal"
                higherIsBetter
              />
            ) : undefined
          }
          subtext={
            refPerf?.f1_score != null
              ? `Reference F1: ${formatNumber(refPerf.f1_score, 4)}`
              : "Reference F1 unavailable"
          }
        />
        <MetricCard
          label="Label Coverage (Ref / Cur)"
          value={`${formatPercent(mm.reference_label_coverage_pct, {
            decimals: 1,
            isAlreadyPercentage: true,
          })} / ${formatPercent(mm.current_label_coverage_pct, {
            decimals: 1,
            isAlreadyPercentage: true,
          })}`}
          subtext={`Eligible rows: ${formatInteger(refPerf?.eligible_count ?? 0)} / ${formatInteger(curPerf?.eligible_count ?? 0)}`}
        />
      </div>

      <div
        role="note"
        className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/40 p-3 flex items-start gap-2.5 text-xs text-[var(--text-secondary)]"
      >
        <Info
          className="h-4 w-4 shrink-0 text-[var(--accent-primary)] mt-0.5"
          aria-hidden="true"
        />
        <span className="flex flex-wrap items-center gap-1.5">
          <span>
            Average Precision uses precision-recall stepwise summation (distinct from trapezoidal PR-AUC). Classification decisions use supplied labels directly without assuming a 0.5 threshold.
          </span>
          <MetricDefinitionTooltip metricKey="average_precision" label="AP info" />
          <MetricDefinitionTooltip metricKey="mcc" label="MCC info" />
        </span>
      </div>

      {/* Compatible-scale charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <ScientificChart
          title="Classification & Ranking Metrics [0, 1]"
          subtitle="Metrics on bounded [0, 1] scale where higher values indicate stronger performance."
          traces={rateTraces}
          height={300}
          isEmpty={rateTraces.length === 0}
          emptyTitle="Classification metrics unavailable"
          emptyMessage="Missing ground truth labels or single-class support prevent plotting classification rates."
          layout={{
            barmode: "group",
            yaxis: { title: { text: "Score [0, 1]" }, range: [0, 1.05] },
          }}
          tabularAlternative={rateTableAlt}
        />

        <ScientificChart
          title="Probabilistic Loss, Calibration & MCC Metrics"
          subtitle="Brier Score, Binary Log Loss, ECE, and MCE (lower is better); MCC spans [-1, 1]."
          traces={lossTraces}
          height={300}
          isEmpty={lossTraces.length === 0}
          emptyTitle="Probabilistic & loss metrics unavailable"
          emptyMessage="Ground truth outcomes and valid probabilities are required for Brier, Log Loss, ECE, and MCC."
          layout={{
            barmode: "group",
            yaxis: { title: { text: "Metric Value" } },
          }}
          tabularAlternative={lossTableAlt}
        />
      </div>

      <ConfusionMatrix
        referenceMatrix={mm.reference_confusion_matrix}
        currentMatrix={mm.current_confusion_matrix}
      />

      <SectionCard
        title="Complete Reference vs. Current Metric Comparison"
        description="Evaluated across eligible labeled records. Heuristic tolerances indicate practical degradation rather than formal statistical significance."
      >
        <MetricComparisonTable comparisons={comparisons} />
      </SectionCard>

      <EvidenceDetails
        warnings={[
          ...(comparison?.comparability_warnings ?? []),
          ...(curPerf?.warnings ?? []),
        ]}
        limitations={[...unavailReasonsList, ...mm.limitations]}
      />

      <AnalyticalAvailabilityPanel
        availability={run.report.analytical_availability}
        filterKeys={[
          "reference_performance",
          "current_performance",
          "performance_comparison",
        ]}
      />
    </div>
  );
}

export function ModelPerformanceView({ runId }: { runId: string }) {
  return (
    <RunWorkspaceShell
      runId={runId}
      pageTitle="Model Performance"
      pageDescription="Binary classification performance metrics, row-normalized confusion matrices, and reference-versus-current comparisons."
    >
      {(run) => <PerformanceContent run={run} />}
    </RunWorkspaceShell>
  );
}
