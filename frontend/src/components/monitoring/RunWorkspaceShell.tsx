"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Bell,
  Clock,
  EyeOff,
  FileSearch,
  Gauge,
  Grid2x2,
  LayoutDashboard,
} from "lucide-react";
import { ReportDownloadButton } from "@/components/monitoring/ReportDownloadButton";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingSkeleton } from "@/components/shared/LoadingSkeleton";
import { PageHeader } from "@/components/shared/PageHeader";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/Button";
import { DriftLensApiError, driftLensApi } from "@/lib/api/client";
import {
  formatInteger,
  formatNumber,
  formatPercent,
  formatTimestamp,
} from "@/lib/formatters/metrics";
import { queryKeys } from "@/lib/query/keys";
import type { MonitoringRunDetail } from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";
import { useWorkspace } from "@/providers/WorkspaceProvider";

interface ReportTab {
  label: string;
  segment: string;
  icon: React.ComponentType<{ className?: string }>;
}

const REPORT_TABS: ReportTab[] = [
  { label: "Overview", segment: "", icon: LayoutDashboard },
  { label: "Data Drift", segment: "/drift", icon: Activity },
  { label: "Performance", segment: "/performance", icon: BarChart3 },
  { label: "Silent Failures", segment: "/failures", icon: EyeOff },
  { label: "Slice Debugger", segment: "/slices", icon: Grid2x2 },
  { label: "Calibration", segment: "/calibration", icon: Gauge },
  { label: "Alerts", segment: "/alerts", icon: Bell },
];

export function RunWorkspaceShell({
  runId,
  pageTitle,
  pageDescription,
  children,
}: {
  runId: string;
  pageTitle?: string;
  pageDescription?: string;
  children: (run: MonitoringRunDetail) => React.ReactNode;
}) {
  const pathname = usePathname();
  const { syncRunContext } = useWorkspace();

  const runQuery = useQuery({
    queryKey: queryKeys.runDetail(runId),
    queryFn: ({ signal }) => driftLensApi.getRun(runId, signal),
    retry: (failureCount, err) => {
      if (err instanceof DriftLensApiError && err.status === 404) {
        return false;
      }
      return failureCount < 1;
    },
  });

  useEffect(() => {
    if (runQuery.data) {
      syncRunContext({
        runId: runQuery.data.run_id,
        modelId: runQuery.data.model_id,
        versionId: runQuery.data.version_id,
      });
    }
  }, [runQuery.data, syncRunContext]);

  if (runQuery.isLoading) {
    return (
      <div className="space-y-6">
        <LoadingSkeleton rows={2} />
        <LoadingSkeleton rows={6} />
      </div>
    );
  }

  if (runQuery.isError) {
    const isNotFound =
      runQuery.error instanceof DriftLensApiError &&
      runQuery.error.status === 404;

    if (isNotFound) {
      return (
        <div className="space-y-6">
          <PageHeader
            title="Monitoring Run Not Found"
            description={`Run identifier '${runId}' does not exist in persisted DuckDB storage.`}
          />
          <EmptyState
            icon={<FileSearch className="h-5 w-5" aria-hidden="true" />}
            title="Unknown monitoring run identifier"
            description="Check the run identifier or select a completed monitoring run from Run History or launch a new execution."
            actions={
              <>
                <Link href="/runs/new">
                  <Button variant="primary" size="sm">
                    New Monitoring Run
                  </Button>
                </Link>
                <Link href="/history">
                  <Button variant="secondary" size="sm">
                    View Run History
                  </Button>
                </Link>
              </>
            }
          />
        </div>
      );
    }

    return (
      <ErrorState
        title="Failed to load monitoring run"
        message={
          runQuery.error instanceof Error
            ? runQuery.error.message
            : "Could not fetch persisted run report."
        }
        onRetry={() => void runQuery.refetch()}
      />
    );
  }

  const run = runQuery.data;
  if (!run) return null;

  const basePath = `/runs/${encodeURIComponent(run.run_id)}`;
  const mm = run.report.model_monitoring;

  return (
    <div className="space-y-6">
      <PageHeader
        title={pageTitle ?? `Run Report`}
        description={
          pageDescription ??
          `Persisted analytical findings for ${run.model_id} (${run.version_id}).`
        }
        badge={<StatusBadge status={run.overall_status} />}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <ReportDownloadButton runId={run.run_id} runDetail={run} />
            <Link href="/">
              <Button variant="secondary" size="sm">
                Workspace Overview
              </Button>
            </Link>
            <Link href="/runs/new">
              <Button variant="primary" size="sm">
                New Run
              </Button>
            </Link>
          </div>
        }
      />

      {/* Run Metadata Summary Strip */}
      <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-4 py-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-5 text-xs">
        <div>
          <span className="block text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
            Run ID
          </span>
          <span
            data-testid="report-run-id"
            className="font-mono-tech font-medium text-[var(--text-primary)] break-all"
          >
            {run.run_id}
          </span>
        </div>
        <div>
          <span className="block text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
            Model / Version
          </span>
          <span className="font-mono-tech text-[var(--text-primary)]">
            {run.model_id} · {run.version_id}
          </span>
        </div>
        <div>
          <span className="block text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
            Dataset Rows (Ref / Cur)
          </span>
          <span className="font-mono-tech text-[var(--text-primary)]">
            {formatInteger(run.reference_row_count)} /{" "}
            {formatInteger(run.current_row_count)}
          </span>
        </div>
        <div>
          <span className="block text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
            Label Coverage (Cur)
          </span>
          <span className="font-mono-tech text-[var(--text-primary)]">
            {formatPercent(mm.current_label_coverage_pct, {
              decimals: 1,
              isAlreadyPercentage: true,
            })}
          </span>
        </div>
        <div>
          <span className="block text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
            Executed · Duration
          </span>
          <span className="font-mono-tech text-[var(--text-primary)] inline-flex items-center gap-1">
            <Clock className="h-3 w-3 text-[var(--text-muted)]" aria-hidden="true" />
            {formatTimestamp(run.created_at)} · {formatNumber(run.duration_ms, 0)} ms
          </span>
        </div>
      </div>

      {/* Sub-navigation Tabs across Run Workspace */}
      <nav
        aria-label="Run report sections"
        className="flex flex-wrap items-center gap-1 border-b border-[var(--border-subtle)] pb-2"
      >
        {REPORT_TABS.map((tab) => {
          const href = `${basePath}${tab.segment}`;
          const Icon = tab.icon;
          const isActive =
            tab.segment === ""
              ? pathname === basePath || pathname === `${basePath}/`
              : pathname.startsWith(href);

          return (
            <Link
              key={tab.label}
              href={href}
              aria-current={isActive ? "page" : undefined}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                isActive
                  ? "bg-[var(--accent-primary-muted)] text-[var(--accent-primary)] border border-[var(--accent-primary)]/30"
                  : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              )}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{tab.label}</span>
            </Link>
          );
        })}
      </nav>

      {children(run)}
    </div>
  );
}
