"use client";

import React from "react";
import { AlertCircle, CheckCircle2, Info, ShieldAlert } from "lucide-react";
import { DataTable, type DataTableColumn } from "@/components/shared/DataTable";
import { MetricCard } from "@/components/shared/MetricCard";
import { MetricDelta } from "@/components/shared/MetricDelta";
import { SectionCard } from "@/components/shared/SectionCard";
import { SeverityBadge } from "@/components/shared/SeverityBadge";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { UnavailableMetric } from "@/components/shared/UnavailableMetric";
import {
  formatDelta,
  formatInteger,
  formatNumber,
  formatPercent,
  formatPercentagePoints,
} from "@/lib/formatters/metrics";
import type {
  AlertSeverity,
  MetricComparison,
  MonitoringRunDetail,
  Recommendation,
} from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";

const SEVERITY_ORDER: AlertSeverity[] = ["critical", "high", "warning", "info"];

const RATE_COMPARISON_METRICS = new Set([
  "accuracy",
  "balanced_accuracy",
  "precision",
  "recall",
  "specificity",
]);

function formatComparisonMetricLabel(name: string): string {
  return name.replace(/_/g, " ");
}

export function extractAccuracyComparison(run: MonitoringRunDetail) {
  return run.report.model_monitoring.performance_comparison?.comparisons.find(
    (c) => c.metric_name === "accuracy"
  );
}

export function KpiOverviewGrid({ run }: { run: MonitoringRunDetail }) {
  const { report } = run;
  const mm = report.model_monitoring;
  const curPerf = mm.current_performance;
  const curCal = mm.current_calibration;
  const curSf = mm.current_silent_failures;
  const drift = report.input_drift;
  const accComparison = extractAccuracyComparison(run);

  const curLabelCovPct = mm.current_label_coverage_pct;
  const unlabeledReason =
    "Ground truth labels unavailable in current batch — metric cannot be evaluated.";

  const curAccVal =
    curPerf && curPerf.accuracy !== null && curPerf.accuracy !== undefined
      ? formatPercent(curPerf.accuracy, { decimals: 2 })
      : null;

  const accDeltaPp =
    accComparison &&
    accComparison.absolute_change !== null &&
    accComparison.absolute_change !== undefined
      ? accComparison.absolute_change * 100
      : null;

  const curF1Val =
    curPerf && curPerf.f1_score !== null && curPerf.f1_score !== undefined
      ? formatNumber(curPerf.f1_score, 4)
      : null;

  const driftCountDisplay = drift
    ? `${formatInteger(drift.drifted_features)} / ${formatInteger(drift.evaluated_features)}`
    : null;

  const driftSubtext = drift
    ? `Drift share: ${formatPercent(drift.drift_share, { decimals: 1 })} · Status: ${drift.dataset_status}`
    : "Input drift unavailable";

  const curEceVal =
    curCal && curCal.ece !== null && curCal.ece !== undefined
      ? formatNumber(curCal.ece, 4)
      : null;

  const hasLabeledSilentRecords =
    curSf !== null &&
    curSf !== undefined &&
    curSf.labeled_eligible_records > 0;

  const hcErrorRateVal =
    hasLabeledSilentRecords &&
    curSf.high_confidence_error_rate !== null &&
    curSf.high_confidence_error_rate !== undefined
      ? formatPercent(curSf.high_confidence_error_rate, { decimals: 2 })
      : null;

  const hcCountVal = hasLabeledSilentRecords
    ? `${formatInteger(curSf.high_confidence_incorrect_count)} / ${formatInteger(curSf.high_confidence_labeled_records)}`
    : null;

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
      <MetricCard
        label="Current Accuracy"
        value={curAccVal}
        unavailableReason={
          curPerf?.unavailable_reasons?.accuracy ?? unlabeledReason
        }
        delta={
          accDeltaPp !== null ? (
            <MetricDelta value={accDeltaPp} unit="pp" higherIsBetter />
          ) : undefined
        }
        subtext={
          curPerf && curPerf.eligible_count > 0
            ? `Ref: ${formatPercent(mm.reference_performance?.accuracy, { decimals: 2 })} · Eligible: ${formatInteger(curPerf.eligible_count)}`
            : "Requires ground truth labels"
        }
      />

      <MetricCard
        label="Current F1 Score"
        value={curF1Val}
        unavailableReason={
          curPerf?.unavailable_reasons?.f1_score ?? unlabeledReason
        }
        subtext={
          mm.reference_performance?.f1_score !== null &&
          mm.reference_performance?.f1_score !== undefined
            ? `Reference F1: ${formatNumber(mm.reference_performance.f1_score, 4)}`
            : "Requires ground truth labels"
        }
      />

      <MetricCard
        label="Input Feature Drift"
        value={driftCountDisplay}
        unavailableReason="Input feature drift unavailable"
        subtext={driftSubtext}
      />

      <MetricCard
        label="Calibration ECE"
        value={curEceVal}
        unavailableReason={unlabeledReason}
        subtext={
          curCal
            ? `${formatInteger(curCal.num_bins)} bins · Eligible: ${formatInteger(curCal.eligible_count)}`
            : "Calibration unavailable"
        }
      />

      <MetricCard
        label="High-Conf Error Rate"
        value={hcErrorRateVal}
        unavailableReason={
          curSf && curSf.labeled_eligible_records > 0
            ? "No high-confidence predictions met threshold"
            : unlabeledReason
        }
        subtext={
          hcCountVal
            ? `Confirmed HC failures: ${hcCountVal} (≥ ${formatPercent(curSf?.confidence_threshold ?? 0.9, { decimals: 0 })})`
            : "Unlabeled predictions are never counted as errors"
        }
      />

      <MetricCard
        label="Label Coverage"
        value={
          curLabelCovPct !== null && curLabelCovPct !== undefined
            ? formatPercent(curLabelCovPct, {
                decimals: 1,
                isAlreadyPercentage: true,
              })
            : null
        }
        unavailableReason="Label coverage unavailable"
        subtext={`Mode: ${mm.capability.mode} · Ref: ${formatPercent(
          mm.reference_label_coverage_pct,
          { decimals: 1, isAlreadyPercentage: true }
        )}`}
      />
    </div>
  );
}

export function SeverityCountsBar({
  countsBySeverity,
  totalAlerts,
  truncated,
  totalBeforeCap,
}: {
  countsBySeverity: Record<string, number>;
  totalAlerts: number;
  truncated?: boolean;
  totalBeforeCap?: number;
}) {
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        {SEVERITY_ORDER.map((sev) => {
          const count = countsBySeverity[sev] ?? 0;
          return (
            <div
              key={sev}
              data-testid={`severity-count-${sev}`}
              className="flex items-center gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2"
            >
              <SeverityBadge severity={sev} />
              <span className="text-sm font-semibold font-mono-tech text-[var(--text-primary)]">
                {formatInteger(count)}
              </span>
            </div>
          );
        })}
        <span className="text-xs font-mono-tech text-[var(--text-secondary)]">
          Total alerts: {formatInteger(totalAlerts)}
          {truncated && totalBeforeCap
            ? ` (slice alerts capped from ${formatInteger(totalBeforeCap)})`
            : ""}
        </span>
      </div>
    </div>
  );
}

export function PerformanceComparisonTable({
  run,
}: {
  run: MonitoringRunDetail;
}) {
  const comparison = run.report.model_monitoring.performance_comparison;
  const rows = comparison?.comparisons ?? [];

  const columns: DataTableColumn<MetricComparison>[] = [
    {
      key: "metric",
      header: "Metric",
      render: (row) => (
        <span className="font-medium capitalize text-[var(--text-primary)]">
          {formatComparisonMetricLabel(row.metric_name)}
        </span>
      ),
    },
    {
      key: "reference",
      header: "Reference",
      align: "right",
      render: (row) => (
        <span className="font-mono-tech">
          {row.reference_value !== null && row.reference_value !== undefined
            ? formatNumber(row.reference_value, 4)
            : "Unavailable"}
        </span>
      ),
    },
    {
      key: "current",
      header: "Current",
      align: "right",
      render: (row) => (
        <span className="font-mono-tech">
          {row.current_value !== null && row.current_value !== undefined
            ? formatNumber(row.current_value, 4)
            : "Unavailable"}
        </span>
      ),
    },
    {
      key: "change",
      header: "Change",
      align: "right",
      render: (row) => {
        if (row.absolute_change === null || row.absolute_change === undefined) {
          return <UnavailableMetric />;
        }
        const higherIsBetter = row.expected_direction === "higher_is_better";
        if (RATE_COMPARISON_METRICS.has(row.metric_name)) {
          return (
            <MetricDelta
              value={row.absolute_change * 100}
              unit="pp"
              higherIsBetter={higherIsBetter}
            />
          );
        }
        return (
          <span className="font-mono-tech text-xs">
            {formatDelta(row.absolute_change, 4)}
          </span>
        );
      },
    },
    {
      key: "tolerance",
      header: "Tolerance",
      align: "right",
      render: (row) => (
        <span className="font-mono-tech text-[var(--text-secondary)]">
          {RATE_COMPARISON_METRICS.has(row.metric_name)
            ? formatPercentagePoints(row.tolerance * 100, {
                decimals: 1,
                signed: false,
              })
            : formatNumber(row.tolerance, 3)}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => {
        const badgeColor =
          row.degradation_status === "degraded"
            ? "var(--status-critical)"
            : row.degradation_status === "improved"
              ? "var(--status-healthy)"
              : row.degradation_status === "stable"
                ? "var(--text-secondary)"
                : "var(--status-unavailable)";
        return (
          <span
            style={{ color: badgeColor }}
            className="text-xs font-mono-tech uppercase font-medium"
          >
            {row.degradation_status}
          </span>
        );
      },
    },
  ];

  return (
    <SectionCard
      title="Reference vs. Current Performance Comparison"
      description="Heuristic tolerance comparison across classification and probabilistic calibration metrics."
    >
      {rows.length === 0 ? (
        <div className="py-4 text-xs text-[var(--text-secondary)] flex items-center gap-2">
          <Info className="h-4 w-4 shrink-0 text-[var(--status-unavailable)]" />
          <span>
            Performance comparisons are unavailable ({comparison?.status ?? run.report.model_monitoring.capability.mode}). Confirm ground truth labels exist in both reference and current batches.
          </span>
        </div>
      ) : (
        <div className="space-y-3">
          {comparison?.comparability_warnings &&
          comparison.comparability_warnings.length > 0 ? (
            <div className="rounded-md border border-[var(--status-warning)]/40 bg-[var(--status-warning-bg)] p-2.5 text-xs text-[var(--text-primary)] space-y-1">
              {comparison.comparability_warnings.map((w, idx) => (
                <p key={idx}>• {w}</p>
              ))}
            </div>
          ) : null}
          <DataTable
            columns={columns}
            rows={rows}
            rowKey={(r) => r.metric_name}
          />
        </div>
      )}
    </SectionCard>
  );
}

export function RecommendationsPanel({
  recommendations,
}: {
  recommendations: Recommendation[];
}) {
  return (
    <SectionCard
      title="Evidence-Based Recommendations"
      description="Deterministic remediation steps traced to measured drift, performance, calibration, or slice findings."
    >
      {recommendations.length === 0 ? (
        <div className="flex items-center gap-2 py-2 text-xs text-[var(--text-secondary)]">
          <CheckCircle2
            className="h-4 w-4 text-[var(--status-healthy)] shrink-0"
            aria-hidden="true"
          />
          <span>No corrective recommendations triggered for this run.</span>
        </div>
      ) : (
        <div className="space-y-3">
          {recommendations.map((rec) => (
            <div
              key={rec.recommendation_id}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3.5 space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold text-[var(--text-primary)]">
                  {rec.title}
                </h3>
                <div className="flex items-center gap-2">
                  <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-1.5 py-0.5 text-[10px] font-mono-tech text-[var(--text-secondary)]">
                    {rec.category}
                  </span>
                  <SeverityBadge severity={rec.priority} />
                </div>
              </div>
              <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                {rec.rationale}
              </p>
              {rec.supporting_evidence.length > 0 ? (
                <div className="text-[11px] font-mono-tech text-[var(--text-secondary)] space-y-0.5">
                  {rec.supporting_evidence.slice(0, 3).map((ev, i) => (
                    <div key={i}>— {ev}</div>
                  ))}
                </div>
              ) : null}
              {rec.next_steps.length > 0 ? (
                <ul className="list-disc pl-4 space-y-0.5 text-xs text-[var(--text-primary)]">
                  {rec.next_steps.slice(0, 4).map((step, i) => (
                    <li key={i}>{step}</li>
                  ))}
                </ul>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </SectionCard>
  );
}

export function StatusReasonsAndAvailability({
  run,
}: {
  run: MonitoringRunDetail;
}) {
  const { report } = run;
  const availabilityEntries = Object.entries(report.analytical_availability);

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <SectionCard
        title="Monitoring Health & Status Reasons"
        description="Distinguishes execution completion from analytical health findings."
        actions={<StatusBadge status={report.overall_status} />}
      >
        <div className="space-y-3">
          {report.status_reasons.length > 0 ? (
            <ul className="space-y-1.5 text-xs text-[var(--text-primary)]">
              {report.status_reasons.map((reason, idx) => (
                <li
                  key={idx}
                  className="flex items-start gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-2.5"
                >
                  <ShieldAlert
                    className="h-3.5 w-3.5 shrink-0 text-[var(--accent-primary)] mt-0.5"
                    aria-hidden="true"
                  />
                  <span>{reason}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-[var(--text-secondary)]">
              No elevated status reasons recorded.
            </p>
          )}
          {report.limitations.length > 0 ? (
            <div className="pt-1">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)] mb-1">
                Analytical Limitations
              </p>
              <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-[var(--text-secondary)]">
                {report.limitations.slice(0, 4).map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      </SectionCard>

      <SectionCard
        title="Evaluation Availability"
        description="Module readiness determined by dataset columns and ground-truth coverage."
      >
        <div className="grid gap-2 sm:grid-cols-2">
          {availabilityEntries.map(([modName, modStatus]) => {
            const available = modStatus === "available";
            return (
              <div
                key={modName}
                className={cn(
                  "flex items-center justify-between rounded border px-3 py-2 text-xs",
                  "border-[var(--border-subtle)] bg-[var(--bg-app)]"
                )}
              >
                <span className="font-mono-tech text-[var(--text-secondary)]">
                  {modName}
                </span>
                <span
                  style={{
                    color: available
                      ? "var(--status-healthy)"
                      : "var(--status-unavailable)",
                  }}
                  className="font-mono-tech font-medium inline-flex items-center gap-1"
                >
                  {available ? (
                    <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  ) : (
                    <AlertCircle className="h-3 w-3" aria-hidden="true" />
                  )}
                  {modStatus}
                </span>
              </div>
            );
          })}
        </div>
      </SectionCard>
    </div>
  );
}
