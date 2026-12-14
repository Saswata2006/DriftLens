"use client";

import React, { useMemo } from "react";
import type { PlotlyTrace } from "plotly.js-dist-min";
import { Info } from "lucide-react";
import {
  AnalyticalAvailabilityPanel,
  EvidenceDetails,
  FilterableDataTable,
  MetricDefinitionTooltip,
  NoDataChartState,
  ScientificChart,
} from "@/components/charts";
import { RunWorkspaceShell } from "@/components/monitoring/RunWorkspaceShell";
import type { DataTableColumn } from "@/components/shared/DataTable";
import { MetricCard } from "@/components/shared/MetricCard";
import { SectionCard } from "@/components/shared/SectionCard";
import { getChartPalette } from "@/lib/charts/theme";
import {
  formatInteger,
  formatNumber,
  formatPercent,
} from "@/lib/formatters/metrics";
import type { FailureRecord, MonitoringRunDetail } from "@/lib/schemas/api";
import { useTheme } from "@/providers/ThemeProvider";

function SilentFailuresContent({ run }: { run: MonitoringRunDetail }) {
  const { theme } = useTheme();
  const colors = getChartPalette(theme);
  const mm = run.report.model_monitoring;
  const curSf = mm.current_silent_failures;
  const refSf = mm.reference_silent_failures;

  const isEligible =
    curSf !== null &&
    curSf !== undefined &&
    curSf.labeled_eligible_records > 0;
  const hasHcRecords =
    isEligible && curSf.high_confidence_labeled_records > 0;

  const hcCorrect = hasHcRecords
    ? Math.max(
        0,
        curSf.high_confidence_labeled_records -
          curSf.high_confidence_incorrect_count
      )
    : 0;

  const chartTraces: PlotlyTrace[] = useMemo(() => {
    if (!hasHcRecords || !curSf) return [];

    return [
      {
        type: "bar",
        name: "High-Conf Correct",
        x: ["Current High-Confidence Predictions"],
        y: [hcCorrect],
        marker: { color: colors.healthy },
      },
      {
        type: "bar",
        name: "High-Conf False Positives",
        x: ["Current High-Confidence Predictions"],
        y: [curSf.false_positive_count],
        marker: { color: colors.high },
      },
      {
        type: "bar",
        name: "High-Conf False Negatives",
        x: ["Current High-Confidence Predictions"],
        y: [curSf.false_negative_count],
        marker: { color: colors.critical },
      },
    ];
  }, [hasHcRecords, curSf, hcCorrect, colors]);

  const breakdownTable = curSf ? (
    <table className="w-full border-collapse text-xs">
      <thead>
        <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
          <th scope="col" className="py-1.5 px-2 text-left">Outcome Bucket</th>
          <th scope="col" className="py-1.5 px-2 text-right">Count</th>
          <th scope="col" className="py-1.5 px-2 text-right">Share of HC Predictions</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-[var(--border-subtle)] font-mono-tech">
        <tr>
          <td className="py-1.5 px-2 text-left font-sans">High-Confidence Correct</td>
          <td className="py-1.5 px-2 text-right">{formatInteger(hcCorrect)}</td>
          <td className="py-1.5 px-2 text-right">
            {hasHcRecords
              ? formatPercent(hcCorrect / curSf.high_confidence_labeled_records, { decimals: 2 })
              : "Unavailable"}
          </td>
        </tr>
        <tr>
          <td className="py-1.5 px-2 text-left font-sans">High-Confidence False Positives</td>
          <td className="py-1.5 px-2 text-right">{formatInteger(curSf.false_positive_count)}</td>
          <td className="py-1.5 px-2 text-right">
            {hasHcRecords
              ? formatPercent(curSf.false_positive_count / curSf.high_confidence_labeled_records, { decimals: 2 })
              : "Unavailable"}
          </td>
        </tr>
        <tr>
          <td className="py-1.5 px-2 text-left font-sans">High-Confidence False Negatives</td>
          <td className="py-1.5 px-2 text-right">{formatInteger(curSf.false_negative_count)}</td>
          <td className="py-1.5 px-2 text-right">
            {hasHcRecords
              ? formatPercent(curSf.false_negative_count / curSf.high_confidence_labeled_records, { decimals: 2 })
              : "Unavailable"}
          </td>
        </tr>
      </tbody>
    </table>
  ) : null;

  const recordColumns: DataTableColumn<FailureRecord>[] = [
    {
      key: "row_index",
      header: "Source Row",
      align: "right",
      render: (r) => (
        <span className="font-mono-tech text-[var(--text-primary)]">
          #{formatInteger(r.row_index)}
        </span>
      ),
    },
    {
      key: "error_type",
      header: "Error Type",
      render: (r) => (
        <span
          style={{
            color:
              r.error_type === "false_negative"
                ? "var(--status-critical)"
                : "var(--status-high)",
          }}
          className="font-mono-tech text-xs font-medium"
        >
          {r.error_type}
        </span>
      ),
    },
    {
      key: "actual",
      header: "Actual Class",
      align: "right",
      render: (r) => <span className="font-mono-tech">{String(r.actual_label)}</span>,
    },
    {
      key: "predicted",
      header: "Predicted Class",
      align: "right",
      render: (r) => <span className="font-mono-tech">{String(r.predicted_label)}</span>,
    },
    {
      key: "probability",
      header: "Positive Prob (p)",
      align: "right",
      render: (r) => <span className="font-mono-tech">{formatNumber(r.probability, 4)}</span>,
    },
    {
      key: "confidence",
      header: "Predicted Confidence",
      align: "right",
      render: (r) => (
        <span className="font-mono-tech font-semibold text-[var(--status-critical)]">
          {formatPercent(r.confidence, { decimals: 2 })}
        </span>
      ),
    },
  ];

  const topFailures = curSf?.top_failures ?? [];

  const thresholdDecimals =
    curSf && Math.round(curSf.confidence_threshold * 1000) % 10 !== 0 ? 1 : 0;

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
            Confirmed silent failures require ground-truth labels. Confidence equals{" "}
            <code className="font-mono-tech">p</code> for positive predictions and{" "}
            <code className="font-mono-tech">1 - p</code> for negative predictions (distinct from{" "}
            <code className="font-mono-tech">max(p, 1-p)</code>). Persisted failure records strip{" "}
            <code className="font-mono-tech">record_id</code> by default and only retain source row positions.
          </span>
          <MetricDefinitionTooltip metricKey="confidence" label="Confidence formula" />
        </span>
      </div>

      {!curSf || !isEligible ? (
        <NoDataChartState
          title="Confirmed Silent Failure Metrics Unavailable"
          reason={
            curSf?.warnings?.[0] ??
            "Ground truth labels are missing or insufficient in the current batch. Unlabeled predictions are never counted as confirmed errors."
          }
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <MetricCard
              label="Confidence Threshold"
              value={formatPercent(curSf.confidence_threshold, {
                decimals: thresholdDecimals,
              })}
              subtext={`High-conf coverage: ${formatPercent(curSf.high_confidence_coverage, { decimals: 2 })}`}
            />
            <MetricCard
              label="Confirmed HC Errors"
              value={`${formatInteger(curSf.high_confidence_incorrect_count)} / ${formatInteger(curSf.high_confidence_labeled_records)}`}
              subtext={`Eligible labeled batch: ${formatInteger(curSf.labeled_eligible_records)} / ${formatInteger(curSf.total_records)}`}
            />
            <MetricCard
              label="High-Conf Error Rate"
              value={
                hasHcRecords && curSf.high_confidence_error_rate != null
                  ? formatPercent(curSf.high_confidence_error_rate, { decimals: 2 })
                  : null
              }
              unavailableReason="Zero high-confidence predictions met the configured threshold"
              subtext={
                refSf?.high_confidence_error_rate != null
                  ? `Reference HC error rate: ${formatPercent(refSf.high_confidence_error_rate, { decimals: 2 })}`
                  : "Overall batch error rate: " + formatPercent(curSf.overall_error_rate, { decimals: 2 })
              }
            />
            <MetricCard
              label="Error Type Breakdown"
              value={`${formatInteger(curSf.false_positive_count)} FP / ${formatInteger(curSf.false_negative_count)} FN`}
              subtext={`Silent failure rate of batch: ${formatPercent(curSf.silent_failure_rate, { decimals: 2 })}`}
            />
            <MetricCard
              label="Exported Detail Records"
              value={formatInteger(topFailures.length)}
              subtext={
                curSf.failure_records_truncated
                  ? `Truncated (${formatInteger(curSf.omitted_failure_record_count)} omitted from export cap)`
                  : "Complete confirmed HC failure list exported"
              }
            />
          </div>

          <ScientificChart
            title="High-Confidence Prediction Outcomes (Correct vs. False Positives / False Negatives)"
            subtitle={`Labeled predictions meeting confidence >= ${formatPercent(curSf.confidence_threshold, { decimals: thresholdDecimals })}.`}
            traces={chartTraces}
            height={260}
            isEmpty={!hasHcRecords}
            emptyTitle="Zero high-confidence labeled predictions"
            emptyMessage="No labeled records met the configured predicted-class confidence threshold."
            layout={{ barmode: "stack", yaxis: { title: { text: "Record Count" } } }}
            tabularAlternative={breakdownTable}
          />

          <SectionCard
            title="Bounded High-Confidence Failure Record Inspector"
            description={
              curSf.failure_records_truncated
                ? `Showing top ${formatInteger(topFailures.length)} highest-confidence confirmed failure records; ${formatInteger(curSf.omitted_failure_record_count)} additional errors omitted by export limit.`
                : `Showing all ${formatInteger(topFailures.length)} confirmed high-confidence failure records.`
            }
          >
            {curSf.failure_records_truncated ? (
              <div
                role="status"
                className="mb-3 rounded border border-[var(--status-warning)]/40 bg-[var(--status-warning-bg)] px-3 py-2 text-xs text-[var(--text-primary)]"
              >
                Export list is truncated ({formatInteger(topFailures.length)} of{" "}
                {formatInteger(curSf.high_confidence_incorrect_count)} total confirmed HC failures). Always rely on the aggregate metrics above rather than counting exported rows.
              </div>
            ) : null}

            <FilterableDataTable
              rows={topFailures}
              columns={recordColumns}
              rowKey={(r) => `${r.row_index}-${r.error_type}`}
              searchPlaceholder="Filter by source row or label..."
              matchesSearch={(row, q) =>
                String(row.row_index).includes(q) ||
                String(row.actual_label).toLowerCase().includes(q) ||
                String(row.predicted_label).toLowerCase().includes(q) ||
                row.error_type.toLowerCase().includes(q)
              }
              filterLabel="Error Type"
              filterOptions={[
                { label: "False Positives", value: "false_positive" },
                { label: "False Negatives", value: "false_negative" },
              ]}
              matchesFilter={(row, val) => row.error_type === val}
              sortOptions={[
                {
                  key: "confidence",
                  label: "Confidence",
                  compare: (a, b) => b.confidence - a.confidence,
                },
                {
                  key: "row_index",
                  label: "Source Row",
                  compare: (a, b) => a.row_index - b.row_index,
                },
                {
                  key: "probability",
                  label: "Probability",
                  compare: (a, b) => b.probability - a.probability,
                },
              ]}
              emptyMessage="No confirmed high-confidence failures recorded in this batch."
            />
          </SectionCard>
        </>
      )}

      <EvidenceDetails warnings={curSf?.warnings ?? []} />

      <AnalyticalAvailabilityPanel
        availability={run.report.analytical_availability}
        filterKeys={["reference_silent_failures", "current_silent_failures"]}
      />
    </div>
  );
}

export function SilentFailureInspectorView({ runId }: { runId: string }) {
  return (
    <RunWorkspaceShell
      runId={runId}
      pageTitle="Silent Failure Inspector"
      pageDescription="Audit confirmed high-confidence incorrect predictions without relying on unverified predictions."
    >
      {(run) => <SilentFailuresContent run={run} />}
    </RunWorkspaceShell>
  );
}
