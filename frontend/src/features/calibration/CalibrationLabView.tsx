"use client";

import React, { useMemo } from "react";
import type { PlotlyTrace } from "plotly.js-dist-min";
import { AlertTriangle, Info } from "lucide-react";
import {
  AnalyticalAvailabilityPanel,
  EvidenceDetails,
  MetricComparisonTable,
  MetricDefinitionTooltip,
  NoDataChartState,
  ScientificChart,
} from "@/components/charts";
import { RunWorkspaceShell } from "@/components/monitoring/RunWorkspaceShell";
import { DataTable, type DataTableColumn } from "@/components/shared/DataTable";
import { MetricCard } from "@/components/shared/MetricCard";
import { MetricDelta } from "@/components/shared/MetricDelta";
import { SectionCard } from "@/components/shared/SectionCard";
import { UnavailableMetric } from "@/components/shared/UnavailableMetric";
import { getChartPalette } from "@/lib/charts/theme";
import {
  formatInteger,
  formatNumber,
  formatPercent,
} from "@/lib/formatters/metrics";
import type { CalibrationBin, MonitoringRunDetail } from "@/lib/schemas/api";
import { useTheme } from "@/providers/ThemeProvider";

interface CombinedBinRow {
  bin_index: number;
  rangeLabel: string;
  refCount: number | null;
  refPredMean: number | null;
  refObsFreq: number | null;
  refGap: number | null;
  curCount: number | null;
  curPredMean: number | null;
  curObsFreq: number | null;
  curGap: number | null;
}

const CALIBRATION_METRIC_NAMES = new Set([
  "brier_score",
  "log_loss",
  "ece",
  "mce",
]);

function CalibrationContent({ run }: { run: MonitoringRunDetail }) {
  const { theme } = useTheme();
  const colors = getChartPalette(theme);
  const mm = run.report.model_monitoring;
  const refCal = mm.reference_calibration;
  const curCal = mm.current_calibration;

  const hasCurrent =
    curCal !== null &&
    curCal !== undefined &&
    curCal.eligible_count > 0 &&
    curCal.bins.length > 0;
  const hasReference =
    refCal !== null &&
    refCal !== undefined &&
    refCal.eligible_count > 0 &&
    refCal.bins.length > 0;

  const populatedRefBins = useMemo(
    () =>
      (refCal?.bins ?? []).filter(
        (b) =>
          b.count > 0 &&
          b.mean_predicted_probability !== null &&
          b.mean_predicted_probability !== undefined &&
          b.observed_positive_frequency !== null &&
          b.observed_positive_frequency !== undefined
      ),
    [refCal]
  );

  const populatedCurBins = useMemo(
    () =>
      (curCal?.bins ?? []).filter(
        (b) =>
          b.count > 0 &&
          b.mean_predicted_probability !== null &&
          b.mean_predicted_probability !== undefined &&
          b.observed_positive_frequency !== null &&
          b.observed_positive_frequency !== undefined
      ),
    [curCal]
  );

  const reliabilityTraces: PlotlyTrace[] = useMemo(() => {
    if (!hasCurrent && !hasReference) return [];
    const traces: PlotlyTrace[] = [
      {
        type: "scatter",
        mode: "lines",
        name: "Perfect Calibration (y = x)",
        x: [0, 1],
        y: [0, 1],
        line: { color: colors.border, dash: "dot", width: 1.5 },
        hoverinfo: "skip",
      },
    ];

    if (populatedRefBins.length > 0) {
      traces.push({
        type: "scatter",
        mode: "lines+markers",
        name: "Reference",
        x: populatedRefBins.map((b) => b.mean_predicted_probability ?? null),
        y: populatedRefBins.map((b) => b.observed_positive_frequency ?? null),
        customdata: populatedRefBins.map((b) => [
          `[${b.lower_bound.toFixed(2)}, ${b.upper_bound.toFixed(2)})`,
          b.count,
          b.absolute_gap ?? 0,
        ]),
        line: { color: colors.reference, width: 2, dash: "dash" },
        marker: { color: colors.reference, size: 7 },
        hovertemplate:
          "Reference %{customdata[0]}<br>Mean Pred: %{x:.4f}<br>Obs Freq: %{y:.4f}<br>n=%{customdata[1]} | Gap: %{customdata[2]:.4f}<extra></extra>",
      });
    }

    if (populatedCurBins.length > 0) {
      traces.push({
        type: "scatter",
        mode: "lines+markers",
        name: "Current",
        x: populatedCurBins.map((b) => b.mean_predicted_probability ?? null),
        y: populatedCurBins.map((b) => b.observed_positive_frequency ?? null),
        customdata: populatedCurBins.map((b) => [
          `[${b.lower_bound.toFixed(2)}, ${b.upper_bound.toFixed(2)})`,
          b.count,
          b.absolute_gap ?? 0,
        ]),
        line: { color: colors.currentSeries, width: 2.5 },
        marker: { color: colors.currentSeries, size: 8 },
        hovertemplate:
          "Current %{customdata[0]}<br>Mean Pred: %{x:.4f}<br>Obs Freq: %{y:.4f}<br>n=%{customdata[1]} | Gap: %{customdata[2]:.4f}<extra></extra>",
      });
    }

    return traces;
  }, [hasCurrent, hasReference, populatedRefBins, populatedCurBins, colors]);

  const combinedBins: CombinedBinRow[] = useMemo(() => {
    const baseBins: CalibrationBin[] =
      curCal?.bins && curCal.bins.length > 0
        ? curCal.bins
        : refCal?.bins ?? [];
    const refMap = new Map((refCal?.bins ?? []).map((b) => [b.bin_index, b]));
    const curMap = new Map((curCal?.bins ?? []).map((b) => [b.bin_index, b]));

    return baseBins.map((b) => {
      const r = refMap.get(b.bin_index);
      const c = curMap.get(b.bin_index);
      return {
        bin_index: b.bin_index,
        rangeLabel: `[${b.lower_bound.toFixed(2)}, ${b.upper_bound.toFixed(2)}${
          b.bin_index === baseBins.length - 1 ? "]" : ")"
        }`,
        refCount: r ? r.count : null,
        refPredMean: r?.mean_predicted_probability ?? null,
        refObsFreq: r?.observed_positive_frequency ?? null,
        refGap: r?.absolute_gap ?? null,
        curCount: c ? c.count : null,
        curPredMean: c?.mean_predicted_probability ?? null,
        curObsFreq: c?.observed_positive_frequency ?? null,
        curGap: c?.absolute_gap ?? null,
      };
    });
  }, [refCal, curCal]);

  const binCountTraces: PlotlyTrace[] = useMemo(() => {
    if (combinedBins.length === 0) return [];
    const traces: PlotlyTrace[] = [];
    if (hasReference) {
      traces.push({
        type: "bar",
        name: "Reference Bin Count",
        x: combinedBins.map((b) => b.rangeLabel),
        y: combinedBins.map((b) => b.refCount),
        marker: { color: colors.reference },
      });
    }
    if (hasCurrent) {
      traces.push({
        type: "bar",
        name: "Current Bin Count",
        x: combinedBins.map((b) => b.rangeLabel),
        y: combinedBins.map((b) => b.curCount),
        marker: { color: colors.currentSeries },
      });
    }
    return traces;
  }, [combinedBins, hasReference, hasCurrent, colors]);

  const binColumns: DataTableColumn<CombinedBinRow>[] = [
    {
      key: "range",
      header: "Probability Bin",
      render: (b) => <span className="font-mono-tech">{b.rangeLabel}</span>,
    },
    {
      key: "ref_n",
      header: "Ref n",
      align: "right",
      render: (b) => (b.refCount !== null ? formatInteger(b.refCount) : "—"),
    },
    {
      key: "ref_pred_obs",
      header: "Ref Pred / Obs",
      align: "right",
      render: (b) =>
        b.refCount === 0 ? (
          <UnavailableMetric label="Empty bin" />
        ) : b.refPredMean !== null && b.refObsFreq !== null ? (
          <span className="font-mono-tech">
            {formatNumber(b.refPredMean, 4)} / {formatNumber(b.refObsFreq, 4)}
          </span>
        ) : (
          <UnavailableMetric />
        ),
    },
    {
      key: "cur_n",
      header: "Cur n",
      align: "right",
      render: (b) => (b.curCount !== null ? formatInteger(b.curCount) : "—"),
    },
    {
      key: "cur_pred_obs",
      header: "Cur Pred / Obs",
      align: "right",
      render: (b) =>
        b.curCount === 0 ? (
          <UnavailableMetric label="Empty bin (0 samples)" />
        ) : b.curPredMean !== null && b.curObsFreq !== null ? (
          <span className="font-mono-tech">
            {formatNumber(b.curPredMean, 4)} / {formatNumber(b.curObsFreq, 4)}
          </span>
        ) : (
          <UnavailableMetric />
        ),
    },
    {
      key: "cur_gap",
      header: "Cur |Gap|",
      align: "right",
      render: (b) =>
        b.curGap !== null ? (
          <span className="font-mono-tech">{formatNumber(b.curGap, 4)}</span>
        ) : (
          <UnavailableMetric label="Empty" />
        ),
    },
  ];

  const calibrationComparisons = useMemo(
    () =>
      (mm.performance_comparison?.comparisons ?? []).filter((c) =>
        CALIBRATION_METRIC_NAMES.has(c.metric_name)
      ),
    [mm.performance_comparison]
  );

  const eceComp = calibrationComparisons.find((c) => c.metric_name === "ece");
  const mceComp = calibrationComparisons.find((c) => c.metric_name === "mce");
  const allWarnings = [
    ...(curCal?.warnings ?? []),
    ...(refCal?.warnings ?? []),
  ];

  const reliabilityTableAlt = (
    <DataTable
      columns={binColumns}
      rows={combinedBins}
      rowKey={(b) => String(b.bin_index)}
    />
  );

  return (
    <div className="space-y-6">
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
            Reliability diagrams evaluate positive-class probability calibration (distinct from predicted-class confidence calibration). Empty probability bins are omitted from plotted curves and never substituted with zero observed frequency.
          </span>
          <MetricDefinitionTooltip metricKey="ece" label="ECE" />
          <MetricDefinitionTooltip metricKey="mce" label="MCE" />
        </span>
      </div>

      {allWarnings.length > 0 ? (
        <div
          role="status"
          data-testid="calibration-sparse-warnings"
          className="rounded-lg border border-[var(--status-warning)]/40 bg-[var(--status-warning-bg)] p-3.5 space-y-1 text-xs text-[var(--text-primary)]"
        >
          <div className="font-semibold flex items-center gap-1.5">
            <AlertTriangle
              className="h-4 w-4 text-[var(--status-warning)] shrink-0"
              aria-hidden="true"
            />
            <span>Calibration Bin & Sampling Warnings</span>
          </div>
          <ul className="list-disc pl-5 space-y-0.5 text-[var(--text-secondary)]">
            {allWarnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <MetricCard
          label="Current ECE"
          value={curCal?.ece != null ? formatNumber(curCal.ece, 4) : null}
          unavailableReason="Labeled probabilities required for ECE"
          delta={
            eceComp?.absolute_change != null ? (
              <MetricDelta
                value={eceComp.absolute_change}
                unit="decimal"
                higherIsBetter={false}
              />
            ) : undefined
          }
          subtext={
            refCal?.ece != null
              ? `Ref ECE: ${formatNumber(refCal.ece, 4)} · ${formatInteger(curCal?.num_bins ?? 10)} bins`
              : "Reference ECE unavailable"
          }
        />
        <MetricCard
          label="Current MCE"
          value={curCal?.mce != null ? formatNumber(curCal.mce, 4) : null}
          unavailableReason="Labeled probabilities required for MCE"
          delta={
            mceComp?.absolute_change != null ? (
              <MetricDelta
                value={mceComp.absolute_change}
                unit="decimal"
                higherIsBetter={false}
              />
            ) : undefined
          }
          subtext={
            refCal?.mce != null
              ? `Ref MCE: ${formatNumber(refCal.mce, 4)}`
              : "Sensitive to sparse bins"
          }
        />
        <MetricCard
          label="Brier Score"
          value={
            curCal?.brier_score != null
              ? formatNumber(curCal.brier_score, 4)
              : null
          }
          unavailableReason="Ground truth required for Brier score"
          subtext={
            refCal?.brier_score != null
              ? `Ref Brier: ${formatNumber(refCal.brier_score, 4)}`
              : undefined
          }
        />
        <MetricCard
          label="Binary Log Loss"
          value={
            curCal?.log_loss != null ? formatNumber(curCal.log_loss, 4) : null
          }
          unavailableReason="Ground truth required for log loss"
          subtext={
            refCal?.log_loss != null
              ? `Ref Log Loss: ${formatNumber(refCal.log_loss, 4)}`
              : undefined
          }
        />
        <MetricCard
          label="Mean Pred / Obs Pos"
          value={
            curCal?.mean_predicted_probability != null &&
            curCal?.observed_positive_frequency != null
              ? `${formatPercent(curCal.mean_predicted_probability, { decimals: 1 })} / ${formatPercent(curCal.observed_positive_frequency, { decimals: 1 })}`
              : null
          }
          unavailableReason="Labeled eligible samples required"
          subtext={`Eligible samples (Ref / Cur): ${formatInteger(refCal?.eligible_count ?? 0)} / ${formatInteger(curCal?.eligible_count ?? 0)}`}
        />
      </div>

      {!hasCurrent && !hasReference ? (
        <NoDataChartState
          title="Probability Calibration Evidence Unavailable"
          reason="Missing ground-truth labels or positive-class probabilities prevent constructing reliability curves."
        />
      ) : (
        <>
          <div className="grid gap-6 lg:grid-cols-2">
            <ScientificChart
              title="Reliability Diagram (Positive-Class Probability)"
              subtitle="Populated bins only; empty bins are skipped rather than plotted as 0% observed frequency."
              traces={reliabilityTraces}
              height={320}
              isEmpty={reliabilityTraces.length <= 1}
              emptyMessage="No populated calibration bins available."
              layout={{
                xaxis: {
                  title: { text: "Mean Predicted Probability" },
                  range: [0, 1],
                },
                yaxis: {
                  title: { text: "Observed Positive Frequency" },
                  range: [0, 1],
                },
              }}
              tabularAlternative={reliabilityTableAlt}
            />

            <ScientificChart
              title="Calibration Bin Sample Counts"
              subtitle="Observation counts per equal-width [0, 1] probability bin (no unpersisted density interpolation)."
              traces={binCountTraces}
              height={320}
              isEmpty={binCountTraces.length === 0}
              emptyMessage="Bin sample counts unavailable."
              layout={{
                barmode: "group",
                xaxis: { title: { text: "Probability Bin" } },
                yaxis: { title: { text: "Sample Count" } },
                margin: { b: 70 },
              }}
              tabularAlternative={reliabilityTableAlt}
            />
          </div>

          {calibrationComparisons.length > 0 ? (
            <SectionCard
              title="Calibration Metric Comparisons (Reference vs. Current)"
              description="Lower Brier Score, Log Loss, ECE, and MCE values indicate better calibration."
            >
              <MetricComparisonTable comparisons={calibrationComparisons} />
            </SectionCard>
          ) : null}

          <SectionCard
            title="Calibration Reliability Bins Table"
            description="Exact bin bounds, sample counts, mean predicted probability, observed positive frequency, and |gap|."
          >
            <DataTable
              columns={binColumns}
              rows={combinedBins}
              rowKey={(b) => String(b.bin_index)}
              emptyMessage="No calibration bins available."
            />
          </SectionCard>
        </>
      )}

      <EvidenceDetails limitations={mm.limitations} />

      <AnalyticalAvailabilityPanel
        availability={run.report.analytical_availability}
        filterKeys={["reference_calibration", "current_calibration"]}
      />
    </div>
  );
}

export function CalibrationLabView({ runId }: { runId: string }) {
  return (
    <RunWorkspaceShell
      runId={runId}
      pageTitle="Calibration Lab"
      pageDescription="Positive-class reliability diagrams, ECE, MCE, Brier score, log loss, and sparse-bin warnings."
    >
      {(run) => <CalibrationContent run={run} />}
    </RunWorkspaceShell>
  );
}
