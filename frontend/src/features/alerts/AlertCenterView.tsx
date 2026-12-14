"use client";

import React, { useMemo, useState } from "react";
import { Info, Search } from "lucide-react";
import { EvidenceDetails } from "@/components/charts";
import {
  RecommendationsPanel,
  SeverityCountsBar,
} from "@/components/monitoring/ReportSummaryPanels";
import { RunWorkspaceShell } from "@/components/monitoring/RunWorkspaceShell";
import { EmptyState } from "@/components/shared/EmptyState";
import { MetricCard } from "@/components/shared/MetricCard";
import { SectionCard } from "@/components/shared/SectionCard";
import { SeverityBadge } from "@/components/shared/SeverityBadge";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { formatInteger, formatNumber } from "@/lib/formatters/metrics";
import type { Alert, AlertSeverity, AlertType, MonitoringRunDetail } from "@/lib/schemas/api";

const ALERT_TYPE_LABELS: Record<AlertType, string> = {
  data_quality: "Data Quality",
  input_drift: "Input Drift",
  model_output_drift: "Model Output Drift",
  model_performance: "Model Performance",
  calibration: "Calibration",
  slice_performance: "Slice Weakness",
  monitoring_availability: "Monitoring Visibility",
};

function formatAlertVal(val: number | string | null | undefined): string {
  if (val === null || val === undefined) return "—";
  if (typeof val === "number") return formatNumber(val, 4);
  return String(val);
}

function AlertCenterContent({ run }: { run: MonitoringRunDetail }) {
  const { report } = run;
  const summary = report.alert_summary;
  const exportedAlerts = summary.alerts;

  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");

  const filteredAlerts = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return exportedAlerts.filter((a: Alert) => {
      if (severityFilter !== "all" && a.severity !== severityFilter) {
        return false;
      }
      if (typeFilter !== "all" && a.alert_type !== typeFilter) {
        return false;
      }
      if (q) {
        const hay = `${a.alert_id} ${a.affected_entity} ${a.metric_name} ${a.evidence_summary} ${a.recommended_action}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [exportedAlerts, severityFilter, typeFilter, searchQuery]);

  const counts = summary.counts_by_severity;
  const authoritativeCritical = counts.critical ?? 0;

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
        <span>
          Overall health status and severity counts come strictly from the authoritative backend report. Warning alerts (e.g., partial visibility or input covariate drift) do not automatically confirm model failure, and omitted slice alerts never downgrade critical status.
        </span>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Authoritative Overall Health"
          value={report.overall_status}
          delta={<StatusBadge status={report.overall_status} />}
          subtext={`${formatInteger(report.status_reasons.length)} status reason(s) recorded`}
        />
        <MetricCard
          label="Authoritative Total Alerts"
          value={formatInteger(summary.total_alerts)}
          subtext={`Critical: ${formatInteger(authoritativeCritical)} · High: ${formatInteger(counts.high ?? 0)}`}
        />
        <MetricCard
          label="Returned Alert Details"
          value={formatInteger(exportedAlerts.length)}
          subtext={
            summary.slice_alerts_truncated
              ? `Slice alert details capped (${formatInteger(summary.total_slice_alerts_before_cap)} total slice alerts)`
              : "All alert records returned in detail list"
          }
        />
        <MetricCard
          label="Recommendations"
          value={formatInteger(report.recommendations.length)}
          subtext="Deterministic investigation and mitigation actions"
        />
      </div>

      <SectionCard
        title="Authoritative Severity Counts & Status Reasons"
        description="Complete severity distribution prior to any slice-detail export cap."
        actions={<StatusBadge status={report.overall_status} />}
      >
        <div className="space-y-4">
          <SeverityCountsBar
            countsBySeverity={summary.counts_by_severity}
            totalAlerts={summary.total_alerts}
            truncated={summary.slice_alerts_truncated}
            totalBeforeCap={summary.total_slice_alerts_before_cap}
          />
          {report.status_reasons.length > 0 ? (
            <ul className="list-disc pl-5 space-y-1 text-xs text-[var(--text-primary)]">
              {report.status_reasons.map((reason, idx) => (
                <li key={idx}>{reason}</li>
              ))}
            </ul>
          ) : null}
        </div>
      </SectionCard>

      {summary.slice_alerts_truncated ? (
        <div
          role="status"
          data-testid="alerts-truncation-notice"
          className="rounded-lg border border-[var(--status-warning)]/40 bg-[var(--status-warning-bg)] p-3 text-xs text-[var(--text-primary)]"
        >
          Detail list truncation active: {formatInteger(exportedAlerts.length)}{" "}
          alert details exported out of {formatInteger(summary.total_alerts)}{" "}
          authoritative alerts ({formatInteger(summary.total_slice_alerts_before_cap)}{" "}
          slice alerts occurred before the configured slice cap). Severity totals and overall health above remain exact.
        </div>
      ) : null}

      <SectionCard
        title={`Alert Investigation Queue (${filteredAlerts.length} matching / ${exportedAlerts.length} exported)`}
        description="Traceable evidence records across data quality, drift, performance, calibration, slices, and visibility."
      >
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search
                className="h-3.5 w-3.5 text-[var(--text-muted)] absolute left-2.5 top-1/2 -translate-y-1/2"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="Search alerts evidence or entity"
                placeholder="Search entity, metric, or evidence..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="h-8 w-64 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] pl-8 pr-2.5 text-xs text-[var(--text-primary)]"
              />
            </div>

            <label className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
              <span>Severity</span>
              <select
                aria-label="Filter alerts by severity"
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className="h-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 text-xs text-[var(--text-primary)]"
              >
                <option value="all">All Severities</option>
                {(["critical", "high", "warning", "info"] as AlertSeverity[]).map(
                  (sev) => (
                    <option key={sev} value={sev}>
                      {sev} ({formatInteger(counts[sev] ?? 0)})
                    </option>
                  )
                )}
              </select>
            </label>

            <label className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
              <span>Category</span>
              <select
                aria-label="Filter alerts by type"
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
                className="h-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 text-xs text-[var(--text-primary)]"
              >
                <option value="all">All Categories</option>
                {(Object.keys(ALERT_TYPE_LABELS) as AlertType[]).map((t) => (
                  <option key={t} value={t}>
                    {ALERT_TYPE_LABELS[t]}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {filteredAlerts.length === 0 ? (
            <EmptyState
              title="No matching alerts"
              description={
                exportedAlerts.length === 0
                  ? "No alerts were triggered for this monitoring run."
                  : "Adjust severity, category, or evidence search filters."
              }
            />
          ) : (
            <div className="space-y-3">
              {filteredAlerts.map((alert) => (
                <article
                  key={alert.alert_id}
                  data-testid={`alert-card-${alert.alert_id}`}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-4 space-y-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={alert.severity} />
                      <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-primary)]">
                        {ALERT_TYPE_LABELS[alert.alert_type]}
                      </span>
                      <span className="font-mono-tech text-xs font-semibold text-[var(--text-primary)]">
                        {alert.affected_entity}
                      </span>
                    </div>
                    <span className="font-mono-tech text-[11px] text-[var(--text-muted)]">
                      {alert.alert_id}
                    </span>
                  </div>

                  <p className="text-xs text-[var(--text-primary)] leading-relaxed">
                    {alert.evidence_summary}
                  </p>

                  <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5 text-[11px] font-mono-tech rounded border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2">
                    <div>
                      <span className="text-[var(--text-muted)] block">Metric</span>
                      <span className="text-[var(--text-primary)]">{alert.metric_name}</span>
                    </div>
                    <div>
                      <span className="text-[var(--text-muted)] block">Observed</span>
                      <span className="text-[var(--text-primary)]">{formatAlertVal(alert.observed_value)}</span>
                    </div>
                    <div>
                      <span className="text-[var(--text-muted)] block">Reference</span>
                      <span className="text-[var(--text-primary)]">{formatAlertVal(alert.reference_value)}</span>
                    </div>
                    <div>
                      <span className="text-[var(--text-muted)] block">Threshold</span>
                      <span className="text-[var(--text-primary)]">{formatAlertVal(alert.threshold)}</span>
                    </div>
                    <div>
                      <span className="text-[var(--text-muted)] block">Sample Support</span>
                      <span className="text-[var(--text-primary)]">
                        {alert.sample_support !== null && alert.sample_support !== undefined
                          ? formatInteger(alert.sample_support)
                          : "—"}
                      </span>
                    </div>
                  </div>

                  <div className="text-xs text-[var(--text-secondary)]">
                    <span className="font-semibold text-[var(--text-primary)]">
                      Recommended investigation:{" "}
                    </span>
                    {alert.recommended_action}
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      </SectionCard>

      <RecommendationsPanel recommendations={report.recommendations} />

      <EvidenceDetails limitations={report.limitations} />
    </div>
  );
}

export function AlertCenterView({ runId }: { runId: string }) {
  return (
    <RunWorkspaceShell
      runId={runId}
      pageTitle="Alert Center"
      pageDescription="Evidence-based alerts ranked by severity with deterministic diagnostic recommendations."
    >
      {(run) => <AlertCenterContent run={run} />}
    </RunWorkspaceShell>
  );
}
