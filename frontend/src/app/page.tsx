"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Boxes, ExternalLink, Info, PlusCircle } from "lucide-react";
import {
  KpiOverviewGrid,
  PerformanceComparisonTable,
  RecommendationsPanel,
  SeverityCountsBar,
} from "@/components/monitoring/ReportSummaryPanels";
import { ApiConnectionIndicator } from "@/components/shared/ApiConnectionIndicator";
import { DataTable, type DataTableColumn } from "@/components/shared/DataTable";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingSkeleton } from "@/components/shared/LoadingSkeleton";
import { MetricCard } from "@/components/shared/MetricCard";
import { PageHeader } from "@/components/shared/PageHeader";
import { SectionCard } from "@/components/shared/SectionCard";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/Button";
import { useApiConnectivity } from "@/hooks/useApiConnectivity";
import { driftLensApi } from "@/lib/api/client";
import {
  formatInteger,
  formatNumber,
  formatTimestamp,
} from "@/lib/formatters/metrics";
import { queryKeys } from "@/lib/query/keys";
import type { MonitoringRunSummary } from "@/lib/schemas/api";
import { useWorkspace } from "@/providers/WorkspaceProvider";

const RUN_COLUMNS: DataTableColumn<MonitoringRunSummary>[] = [
  {
    key: "run_id",
    header: "Run ID",
    render: (row) => (
      <Link
        href={`/runs/${encodeURIComponent(row.run_id)}`}
        className="font-mono-tech text-[var(--accent-primary)] hover:underline"
      >
        {row.run_id}
      </Link>
    ),
  },
  {
    key: "model_id",
    header: "Model",
    render: (row) => (
      <span className="font-mono-tech">
        {row.model_id} · {row.version_id}
      </span>
    ),
  },
  {
    key: "status",
    header: "Overall Status",
    render: (row) => <StatusBadge status={row.overall_status} />,
  },
  {
    key: "rows",
    header: "Ref / Cur Rows",
    align: "right",
    render: (row) =>
      `${formatInteger(row.reference_row_count)} / ${formatInteger(row.current_row_count)}`,
  },
  {
    key: "duration",
    header: "Duration (ms)",
    align: "right",
    render: (row) => formatNumber(row.duration_ms, 1),
  },
  {
    key: "created_at",
    header: "Executed At",
    render: (row) => (
      <span className="font-mono-tech text-[var(--text-secondary)]">
        {formatTimestamp(row.created_at)}
      </span>
    ),
  },
];

export default function OverviewPage() {
  const connectivity = useApiConnectivity();
  const { models, runs, isLoadingModels, isLoadingRuns, selectedRunId } =
    useWorkspace();

  const effectiveRunId = selectedRunId ?? runs[0]?.run_id ?? null;

  const runDetailQuery = useQuery({
    queryKey: queryKeys.runDetail(effectiveRunId ?? "__none__"),
    queryFn: ({ signal }) => driftLensApi.getRun(effectiveRunId!, signal),
    enabled: Boolean(effectiveRunId),
  });

  const isLoading = isLoadingModels || isLoadingRuns;
  const activeRun = runDetailQuery.data ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Observability Workspace"
        description="Model-agnostic tabular binary classification monitoring for input drift, calibration, confirmed silent failures, and slice debugging."
        badge={<ApiConnectionIndicator />}
        actions={
          <>
            <Link href="/models">
              <Button variant="secondary" size="sm">
                <Boxes className="h-3.5 w-3.5" aria-hidden="true" />
                Register Model
              </Button>
            </Link>
            <Link href="/runs/new">
              <Button variant="primary" size="sm">
                <PlusCircle className="h-3.5 w-3.5" aria-hidden="true" />
                New Monitoring Run
              </Button>
            </Link>
          </>
        }
      />

      {connectivity.state === "disconnected" ? (
        <ErrorState
          title="Backend API unreachable"
          message={
            connectivity.errorMessage ??
            "Start the DriftLens FastAPI backend on http://127.0.0.1:8000 to inspect models and monitoring runs."
          }
        />
      ) : null}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Registered Models"
          value={isLoadingModels ? null : formatInteger(models.length)}
          subtext="Configured binary classification models in DuckDB registry."
          unavailableReason="Waiting for API response"
        />
        <MetricCard
          label="Monitoring Runs"
          value={isLoadingRuns ? null : formatInteger(runs.length)}
          subtext="Completed monitoring executions persisted across restarts."
          unavailableReason="Waiting for API response"
        />
        <MetricCard
          label="Backend Capacity"
          value={
            connectivity.activeRuns !== null &&
            connectivity.maxConcurrentRuns !== null
              ? `${connectivity.activeRuns} / ${connectivity.maxConcurrentRuns}`
              : null
          }
          subtext="Active / max concurrent monitoring executions (single-worker DuckDB)."
          unavailableLabel={connectivity.capacityState === "loading" ? "Loading" : undefined}
          unavailableReason={
            connectivity.capacityState === "authentication_required"
              ? "Owner session expired. Sign in again."
              : connectivity.capacityState === "loading"
                ? "Loading authenticated operational metrics"
                : connectivity.state === "disconnected"
                  ? "Backend API unreachable"
                  : connectivity.state === "degraded"
                    ? "Database readiness unavailable"
                    : "Authenticated operational metrics unavailable"
          }
        />
        <MetricCard
          label="Selected Run"
          value={effectiveRunId}
          delta={
            activeRun ? (
              <StatusBadge status={activeRun.overall_status} />
            ) : undefined
          }
          subtext={
            activeRun
              ? `${activeRun.model_id} · ${activeRun.version_id} · ${formatTimestamp(activeRun.created_at)}`
              : "No monitoring run selected yet."
          }
          unavailableReason="No run created yet"
        />
      </div>

      {isLoading ? (
        <SectionCard title="Workspace Activity">
          <LoadingSkeleton rows={4} />
        </SectionCard>
      ) : runs.length === 0 ? (
        <EmptyState
          title="No monitoring runs recorded yet"
          description="DriftLens separates data quality checks, statistical feature drift, model performance & calibration, and slice-level debugging. Register a model contract or launch a synthetic demo monitoring run."
          actions={
            <>
              <Link href="/models">
                <Button variant="secondary" size="sm">
                  Register Model
                </Button>
              </Link>
              <Link href="/runs/new">
                <Button variant="primary" size="sm">
                  Create Monitoring Run
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </Link>
            </>
          }
        />
      ) : (
        <div className="space-y-6">
          {runDetailQuery.isLoading ? (
            <SectionCard title="Selected Run Analytical Summary">
              <LoadingSkeleton rows={4} />
            </SectionCard>
          ) : runDetailQuery.isError ? (
            <ErrorState
              title="Failed to load selected run report"
              message={
                runDetailQuery.error instanceof Error
                  ? runDetailQuery.error.message
                  : "Unable to retrieve run details."
              }
              onRetry={() => void runDetailQuery.refetch()}
            />
          ) : activeRun ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-4 py-3">
                <div className="flex flex-wrap items-center gap-3">
                  <StatusBadge status={activeRun.overall_status} />
                  <span className="text-xs text-[var(--text-secondary)]">
                    Active Report:{" "}
                    <span className="font-mono-tech font-semibold text-[var(--text-primary)]">
                      {activeRun.run_id}
                    </span>{" "}
                    ({activeRun.model_id} · {activeRun.version_id})
                  </span>
                </div>
                <Link href={`/runs/${encodeURIComponent(activeRun.run_id)}`}>
                  <Button variant="secondary" size="sm">
                    Open Full Run Workspace
                    <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </Link>
              </div>

              {activeRun.overall_status === "limited_visibility" ||
              activeRun.overall_status === "insufficient_data" ||
              activeRun.overall_status === "invalid_input" ? (
                <div
                  role="status"
                  className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 p-3.5 flex items-start gap-2.5 text-xs text-[var(--text-secondary)]"
                >
                  <Info
                    className="h-4 w-4 shrink-0 text-[var(--accent-primary)] mt-0.5"
                    aria-hidden="true"
                  />
                  <div className="space-y-1">
                    <p className="font-medium text-[var(--text-primary)]">
                      Analytical visibility is restricted ({activeRun.overall_status})
                    </p>
                    <p>
                      {activeRun.report.status_reasons[0] ??
                        "Missing ground truth labels or insufficient observations prevent full performance evaluation. Unavailable metrics are preserved explicitly rather than reported as zero or healthy."}
                    </p>
                  </div>
                </div>
              ) : null}

              <KpiOverviewGrid run={activeRun} />

              <SectionCard
                title="Alert Severity Summary"
                description="Authoritative severity totals recorded across all analytical detectors."
              >
                <SeverityCountsBar
                  countsBySeverity={activeRun.report.alert_summary.counts_by_severity}
                  totalAlerts={activeRun.report.alert_summary.total_alerts}
                  truncated={activeRun.report.alert_summary.slice_alerts_truncated}
                  totalBeforeCap={
                    activeRun.report.alert_summary.total_slice_alerts_before_cap
                  }
                />
              </SectionCard>

              <PerformanceComparisonTable run={activeRun} />

              <RecommendationsPanel
                recommendations={activeRun.report.recommendations}
              />
            </>
          ) : null}

          <SectionCard
            title="Recent Monitoring Runs"
            description="Authoritative run summaries fetched from GET /api/v1/runs."
            actions={
              <Link href="/history">
                <Button variant="ghost" size="sm">
                  View History
                </Button>
              </Link>
            }
          >
            <DataTable
              columns={RUN_COLUMNS}
              rows={runs.slice(0, 10)}
              rowKey={(r) => r.run_id}
            />
          </SectionCard>
        </div>
      )}
    </div>
  );
}
