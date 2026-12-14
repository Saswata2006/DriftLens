"use client";

import React from "react";
import { useParams } from "next/navigation";
import {
  KpiOverviewGrid,
  PerformanceComparisonTable,
  RecommendationsPanel,
  SeverityCountsBar,
  StatusReasonsAndAvailability,
} from "@/components/monitoring/ReportSummaryPanels";
import { RunWorkspaceShell } from "@/components/monitoring/RunWorkspaceShell";
import { SectionCard } from "@/components/shared/SectionCard";

export default function RunReportOverviewPage() {
  const params = useParams<{ id: string }>();
  const runId = typeof params.id === "string" ? params.id : "";

  return (
    <RunWorkspaceShell runId={runId}>
      {(run) => (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/40 px-3.5 py-2 text-xs">
            <span>
              Execution Status:{" "}
              <span className="font-mono-tech font-medium text-[var(--text-primary)]">
                {run.execution_status}
              </span>
            </span>
            <span className="font-mono-tech text-[var(--text-secondary)]">
              Schema v{run.schema_version} · Fingerprints ref:{run.reference_fingerprint.slice(0, 10)}… cur:{run.current_fingerprint.slice(0, 10)}…
            </span>
          </div>

          <KpiOverviewGrid run={run} />

          <SectionCard
            title="Alert Severity Summary"
            description="Complete alert counts persisted for this run (across data quality, drift, performance, calibration, and slices)."
          >
            <SeverityCountsBar
              countsBySeverity={run.report.alert_summary.counts_by_severity}
              totalAlerts={run.report.alert_summary.total_alerts}
              truncated={run.report.alert_summary.slice_alerts_truncated}
              totalBeforeCap={
                run.report.alert_summary.total_slice_alerts_before_cap
              }
            />
          </SectionCard>

          <StatusReasonsAndAvailability run={run} />

          <PerformanceComparisonTable run={run} />

          <RecommendationsPanel recommendations={run.report.recommendations} />
        </div>
      )}
    </RunWorkspaceShell>
  );
}
