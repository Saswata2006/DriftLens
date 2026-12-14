"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import type { PlotlyTrace } from "plotly.js-dist-min";
import {
  AlertTriangle,
  Boxes,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  ExternalLink,
  History,
  Info,
  PlusCircle,
  Search,
  ShieldAlert,
} from "lucide-react";
import { ScientificChart } from "@/components/charts";
import { ReportDownloadButton } from "@/components/monitoring/ReportDownloadButton";
import { DataTable, type DataTableColumn } from "@/components/shared/DataTable";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingSkeleton } from "@/components/shared/LoadingSkeleton";
import { MetricCard } from "@/components/shared/MetricCard";
import { PageHeader } from "@/components/shared/PageHeader";
import { SectionCard } from "@/components/shared/SectionCard";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/Button";
import {
  HISTORICAL_METRICS_META,
  type HistoricalMetricKey,
  buildSeriesPlotArrays,
  partitionHistoryPoints,
} from "@/lib/analytics/history";
import { driftLensApi } from "@/lib/api/client";
import { getChartPalette } from "@/lib/charts/theme";
import {
  formatInteger,
  formatNumber,
  formatPercent,
  formatTimestamp,
} from "@/lib/formatters/metrics";
import { queryKeys } from "@/lib/query/keys";
import type {
  HistoryPoint,
  OverallMonitoringStatus,
} from "@/lib/schemas/api";
import { useTheme } from "@/providers/ThemeProvider";
import { useWorkspace } from "@/providers/WorkspaceProvider";

const PERFORMANCE_METRIC_OPTIONS: HistoricalMetricKey[] = [
  "accuracy",
  "f1_score",
  "roc_auc",
  "high_confidence_error_rate",
];

const SECONDARY_METRIC_OPTIONS: HistoricalMetricKey[] = [
  "ece",
  "drift_share",
  "current_label_coverage_pct",
];

const ALL_STATUSES: OverallMonitoringStatus[] = [
  "healthy",
  "warning",
  "action_required",
  "critical",
  "limited_visibility",
  "insufficient_data",
  "invalid_input",
];

const SERIES_DASHES: Array<"solid" | "dash" | "dot" | "dashdot"> = [
  "solid",
  "dash",
  "dot",
  "dashdot",
];

function CopyRunIdButton({ runId }: { runId: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(runId);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Ignore clipboard failures in restricted environments
    }
  };

  return (
    <button
      type="button"
      aria-label={`Copy run ID ${runId}`}
      title="Copy run identifier"
      onClick={() => void handleCopy()}
      className="inline-flex items-center justify-center rounded p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] cursor-pointer"
    >
      {copied ? (
        <Check
          className="h-3 w-3 text-[var(--status-healthy)]"
          aria-hidden="true"
        />
      ) : (
        <Copy className="h-3 w-3" aria-hidden="true" />
      )}
    </button>
  );
}

function buildMetricTraces(
  metricKey: HistoricalMetricKey,
  partitioned: ReturnType<typeof partitionHistoryPoints>,
  paletteColors: string[]
): PlotlyTrace[] {
  const meta = HISTORICAL_METRICS_META[metricKey];
  const traces: PlotlyTrace[] = [];

  for (let idx = 0; idx < partitioned.series.length; idx++) {
    const ser = partitioned.series[idx];
    const { x, y, customdata } = buildSeriesPlotArrays(ser, metricKey);

    const hasAnyValue = y.some((val) => val !== null);
    if (!hasAnyValue) continue;

    const color = paletteColors[idx % paletteColors.length];
    const dash = SERIES_DASHES[idx % SERIES_DASHES.length];

    traces.push({
      type: "scatter",
      mode: ser.canConnectLines ? "lines+markers" : "markers",
      name: ser.label,
      x,
      y,
      connectgaps: false,
      line: { color, width: 2, dash },
      marker: { color, size: 8 },
      customdata: customdata.map((pt) =>
        pt
          ? [
              pt.run_id,
              pt.version ? `v${pt.version}` : pt.version_id,
              pt.current_label_coverage_pct != null
                ? `${pt.current_label_coverage_pct.toFixed(1)}%`
                : "Unavailable",
              formatInteger(pt.current_row_count),
              pt.overall_status,
            ]
          : ["—", "—", "—", "—", "—"]
      ),
      hovertemplate:
        `<b>%{customdata[0]}</b> (%{customdata[1]})<br>` +
        `Executed (UTC): %{x}<br>` +
        `${meta.label}: %{y:.2f}<br>` +
        `Label Cov: %{customdata[2]} · Rows: %{customdata[3]}<br>` +
        `Status: %{customdata[4]}<extra></extra>`,
    });
  }

  return traces;
}

export function HistoryWorkspaceView() {
  const router = useRouter();
  const { theme } = useTheme();
  const colors = getChartPalette(theme);
  const {
    models,
    isLoadingModels,
    selectedModelId,
    setSelectedModelId,
    selectedVersionId,
    setSelectedVersionId,
    syncRunContext,
  } = useWorkspace();

  const effectiveModelId = selectedModelId ?? models[0]?.model_id ?? null;

  const [localVersionFilter, setLocalVersionFilter] = useState<string | null>(null);
  const [pageSize, setPageSize] = useState<number>(50);
  const [pageIndex, setPageIndex] = useState<number>(0);
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("asc");

  // Loaded-page filters (clearly labeled as page-scoped)
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [dateFrom, setDateFrom] = useState<string>("");
  const [dateTo, setDateTo] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");

  // Metric panel selectors
  const [perfMetric, setPerfMetric] = useState<HistoricalMetricKey>("accuracy");
  const [secondaryMetric, setSecondaryMetric] =
    useState<HistoricalMetricKey>("ece");

  const modelDetailQuery = useQuery({
    queryKey: queryKeys.modelDetail(effectiveModelId ?? "__none__"),
    queryFn: ({ signal }) => driftLensApi.getModel(effectiveModelId!, signal),
    enabled: Boolean(effectiveModelId),
  });

  const modelVersions = useMemo(
    () => modelDetailQuery.data?.versions ?? [],
    [modelDetailQuery.data]
  );

  const versionFilter = useMemo(() => {
    if (!effectiveModelId) return "";
    const candidate =
      localVersionFilter !== null ? localVersionFilter : (selectedVersionId ?? "");
    if (!candidate) return "";
    if (modelDetailQuery.isSuccess) {
      return modelVersions.some((v) => v.version_id === candidate) ? candidate : "";
    }
    return candidate;
  }, [
    effectiveModelId,
    localVersionFilter,
    selectedVersionId,
    modelDetailQuery.isSuccess,
    modelVersions,
  ]);

  const historyQuery = useQuery({
    queryKey: queryKeys.modelHistory({
      modelId: effectiveModelId ?? "__none__",
      versionId: versionFilter || null,
      limit: pageSize,
      offset: pageIndex * pageSize,
      sortOrder,
    }),
    queryFn: ({ signal }) =>
      driftLensApi.getModelHistory(
        {
          modelId: effectiveModelId!,
          versionId: versionFilter || null,
          limit: pageSize,
          offset: pageIndex * pageSize,
          sortOrder,
        },
        signal
      ),
    enabled: Boolean(effectiveModelId),
  });

  const activeModelObj = useMemo(
    () => models.find((m) => m.model_id === effectiveModelId) ?? null,
    [models, effectiveModelId]
  );

  const loadedPoints = useMemo(
    () => historyQuery.data?.points ?? [],
    [historyQuery.data]
  );

  const filteredPoints = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return loadedPoints.filter((pt) => {
      if (statusFilter !== "all" && pt.overall_status !== statusFilter) {
        return false;
      }
      const utcDay = pt.execution_timestamp.slice(0, 10);
      if (dateFrom && utcDay < dateFrom) return false;
      if (dateTo && utcDay > dateTo) return false;
      if (q) {
        const hay =
          `${pt.run_id} ${pt.version_id} ${pt.version ?? ""} ${pt.reference_fingerprint} ${pt.overall_status}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [loadedPoints, statusFilter, dateFrom, dateTo, searchQuery]);

  const backendWarnings = useMemo(
    () => historyQuery.data?.comparability_warnings ?? [],
    [historyQuery.data]
  );

  const partitioned = useMemo(
    () => partitionHistoryPoints(filteredPoints, backendWarnings),
    [filteredPoints, backendWarnings]
  );

  const seriesPalette = useMemo(
    () => [
      colors.currentSeries,
      colors.warning,
      colors.high,
      colors.healthy,
      colors.critical,
      colors.reference,
    ],
    [colors]
  );

  const perfTraces = useMemo(
    () => buildMetricTraces(perfMetric, partitioned, seriesPalette),
    [perfMetric, partitioned, seriesPalette]
  );

  const secondaryTraces = useMemo(
    () => buildMetricTraces(secondaryMetric, partitioned, seriesPalette),
    [secondaryMetric, partitioned, seriesPalette]
  );

  const alertSeverityTraces: PlotlyTrace[] = useMemo(() => {
    const pts = partitioned.orderedPoints;
    if (pts.length === 0) return [];
    const xLabels = pts.map(
      (pt) => `${pt.run_id.slice(0, 10)} (${formatTimestamp(pt.execution_timestamp).slice(11, 16)})`
    );

    return [
      {
        type: "bar",
        name: "Critical",
        x: xLabels,
        y: pts.map((p) => p.alert_critical_count),
        marker: { color: colors.critical },
      },
      {
        type: "bar",
        name: "High",
        x: xLabels,
        y: pts.map((p) => p.alert_high_count),
        marker: { color: colors.high },
      },
      {
        type: "bar",
        name: "Warning",
        x: xLabels,
        y: pts.map((p) => p.alert_warning_count),
        marker: { color: colors.warning },
      },
      {
        type: "bar",
        name: "Info",
        x: xLabels,
        y: pts.map((p) => p.alert_info_count),
        marker: { color: colors.reference },
      },
    ];
  }, [partitioned.orderedPoints, colors]);

  const latestPoint = useMemo(() => {
    const pts = partitioned.orderedPoints;
    return pts.length > 0 ? pts[pts.length - 1] : null;
  }, [partitioned.orderedPoints]);

  const perfMeta = HISTORICAL_METRICS_META[perfMetric];
  const secondaryMeta = HISTORICAL_METRICS_META[secondaryMetric];

  const handleOpenRun = (pt: HistoryPoint) => {
    syncRunContext({
      modelId: pt.model_id,
      versionId: pt.version_id,
      runId: pt.run_id,
    });
    router.push(`/runs/${encodeURIComponent(pt.run_id)}`);
  };

  const totalRuns = historyQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(totalRuns / pageSize));
  const showingStart = totalRuns === 0 ? 0 : pageIndex * pageSize + 1;
  const showingEnd = Math.min(totalRuns, pageIndex * pageSize + loadedPoints.length);

  const hasLoadedFilters =
    statusFilter !== "all" ||
    Boolean(dateFrom) ||
    Boolean(dateTo) ||
    Boolean(searchQuery.trim());

  const renderMetricTableAlt = (metricKey: HistoricalMetricKey) => {
    const meta = HISTORICAL_METRICS_META[metricKey];
    return (
      <table className="w-full border-collapse text-xs">
        <thead>
          <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
            <th scope="col" className="py-1.5 px-2 text-left">Run ID</th>
            <th scope="col" className="py-1.5 px-2 text-left">Version</th>
            <th scope="col" className="py-1.5 px-2 text-left">Executed (UTC)</th>
            <th scope="col" className="py-1.5 px-2 text-right">{meta.label}</th>
            <th scope="col" className="py-1.5 px-2 text-right">Label Cov</th>
            <th scope="col" className="py-1.5 px-2 text-left">Ref Fingerprint</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--border-subtle)] font-mono-tech">
          {partitioned.orderedPoints.map((pt) => {
            const val = pt[metricKey];
            const formatted =
              val == null
                ? "Unavailable"
                : meta.unit === "percent"
                  ? formatPercent(val, { decimals: 2 })
                  : meta.unit === "percent_already"
                    ? formatPercent(val, { decimals: 1, isAlreadyPercentage: true })
                    : formatNumber(val, 4);
            return (
              <tr key={pt.run_id}>
                <td className="py-1.5 px-2 text-left">{pt.run_id}</td>
                <td className="py-1.5 px-2 text-left">{pt.version ?? pt.version_id}</td>
                <td className="py-1.5 px-2 text-left">{formatTimestamp(pt.execution_timestamp)}</td>
                <td className="py-1.5 px-2 text-right">{formatted}</td>
                <td className="py-1.5 px-2 text-right">
                  {formatPercent(pt.current_label_coverage_pct, { decimals: 1, isAlreadyPercentage: true })}
                </td>
                <td className="py-1.5 px-2 text-left">{pt.reference_fingerprint.slice(0, 12)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    );
  };

  const alertTableAlt = (
    <table className="w-full border-collapse text-xs">
      <thead>
        <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
          <th scope="col" className="py-1.5 px-2 text-left">Run ID</th>
          <th scope="col" className="py-1.5 px-2 text-left">Executed (UTC)</th>
          <th scope="col" className="py-1.5 px-2 text-right">Critical</th>
          <th scope="col" className="py-1.5 px-2 text-right">High</th>
          <th scope="col" className="py-1.5 px-2 text-right">Warning</th>
          <th scope="col" className="py-1.5 px-2 text-right">Info</th>
          <th scope="col" className="py-1.5 px-2 text-right">Total</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-[var(--border-subtle)] font-mono-tech">
        {partitioned.orderedPoints.map((pt) => (
          <tr key={pt.run_id}>
            <td className="py-1.5 px-2 text-left">{pt.run_id}</td>
            <td className="py-1.5 px-2 text-left">{formatTimestamp(pt.execution_timestamp)}</td>
            <td className="py-1.5 px-2 text-right">{pt.alert_critical_count}</td>
            <td className="py-1.5 px-2 text-right">{pt.alert_high_count}</td>
            <td className="py-1.5 px-2 text-right">{pt.alert_warning_count}</td>
            <td className="py-1.5 px-2 text-right">{pt.alert_info_count}</td>
            <td className="py-1.5 px-2 text-right">{pt.total_alerts}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );

  const runColumns: DataTableColumn<HistoryPoint>[] = [
    {
      key: "run_id",
      header: "Run ID",
      render: (pt) => (
        <div className="inline-flex items-center gap-1">
          <button
            type="button"
            onClick={() => handleOpenRun(pt)}
            className="font-mono-tech text-[var(--accent-primary)] hover:underline cursor-pointer text-left"
          >
            {pt.run_id}
          </button>
          <CopyRunIdButton runId={pt.run_id} />
        </div>
      ),
    },
    {
      key: "model_version",
      header: "Model · Version",
      render: (pt) => (
        <div className="text-xs">
          <div className="font-medium text-[var(--text-primary)]">
            {activeModelObj?.name ?? pt.model_id}
          </div>
          <div className="font-mono-tech text-[11px] text-[var(--text-secondary)]">
            {pt.version ? `v${pt.version}` : pt.version_id} · ref:{pt.reference_fingerprint.slice(0, 8)}
          </div>
        </div>
      ),
    },
    {
      key: "executed_at",
      header: "Executed At (UTC)",
      render: (pt) => (
        <span className="font-mono-tech text-[var(--text-secondary)]">
          {formatTimestamp(pt.execution_timestamp)}
        </span>
      ),
    },
    {
      key: "execution_status",
      header: "Execution",
      render: (pt) => (
        <span className="rounded bg-[var(--bg-elevated)] px-1.5 py-0.5 text-[11px] font-mono-tech text-[var(--text-primary)]">
          {pt.execution_status}
        </span>
      ),
    },
    {
      key: "overall_status",
      header: "Overall Health",
      render: (pt) => <StatusBadge status={pt.overall_status} />,
    },
    {
      key: "rows",
      header: "Ref / Cur",
      align: "right",
      render: (pt) =>
        `${formatInteger(pt.reference_row_count)} / ${formatInteger(pt.current_row_count)}`,
    },
    {
      key: "accuracy",
      header: "Accuracy",
      align: "right",
      render: (pt) =>
        pt.accuracy != null
          ? formatPercent(pt.accuracy, { decimals: 2 })
          : "Unavailable",
    },
    {
      key: "f1_score",
      header: "F1",
      align: "right",
      render: (pt) =>
        pt.f1_score != null ? formatNumber(pt.f1_score, 4) : "Unavailable",
    },
    {
      key: "drift_share",
      header: "Drift Share",
      align: "right",
      render: (pt) =>
        pt.drift_share != null
          ? formatPercent(pt.drift_share, { decimals: 1 })
          : "Unavailable",
    },
    {
      key: "label_cov",
      header: "Label Cov",
      align: "right",
      render: (pt) =>
        pt.current_label_coverage_pct != null
          ? formatPercent(pt.current_label_coverage_pct, {
              decimals: 1,
              isAlreadyPercentage: true,
            })
          : "Unavailable",
    },
    {
      key: "severity_counts",
      header: "Alerts (C / H / W / I)",
      align: "right",
      render: (pt) => (
        <span
          className="font-mono-tech text-xs"
          title={`Total authoritative alerts: ${pt.total_alerts}`}
        >
          {pt.alert_critical_count} / {pt.alert_high_count} /{" "}
          {pt.alert_warning_count} / {pt.alert_info_count}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      align: "right",
      render: (pt) => (
        <div className="inline-flex items-center justify-end gap-1.5">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => handleOpenRun(pt)}
            aria-label={`Open run ${pt.run_id}`}
          >
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Open</span>
          </Button>
          <ReportDownloadButton
            runId={pt.run_id}
            variant="ghost"
            size="sm"
            label="JSON"
          />
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Run History"
        description="Inspect persisted monitoring runs, reliability trends, authoritative alert severity history, and cross-run comparability safeguards."
        actions={
          <Link href="/runs/new">
            <Button variant="primary" size="sm">
              <PlusCircle className="h-3.5 w-3.5" aria-hidden="true" />
              New Monitoring Run
            </Button>
          </Link>
        }
      />

      {isLoadingModels ? (
        <LoadingSkeleton rows={4} />
      ) : models.length === 0 ? (
        <EmptyState
          icon={<Boxes className="h-5 w-5" aria-hidden="true" />}
          title="No registered models available"
          description="Register a model or launch a synthetic demo monitoring run to populate historical reliability trends."
          actions={
            <>
              <Link href="/models">
                <Button variant="secondary" size="sm">
                  Register Model
                </Button>
              </Link>
              <Link href="/runs/new">
                <Button variant="primary" size="sm">
                  New Monitoring Run
                </Button>
              </Link>
            </>
          }
        />
      ) : (
        <>
          {/* Scope & Timestamp Semantics Caveat */}
          <div
            role="note"
            className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/40 p-3 flex items-start gap-2.5 text-xs text-[var(--text-secondary)]"
          >
            <Info
              className="h-4 w-4 shrink-0 text-[var(--accent-primary)] mt-0.5"
              aria-hidden="true"
            />
            <div className="space-y-0.5">
              <p>
                <strong className="text-[var(--text-primary)]">
                  Execution Time vs. Observation Time:
                </strong>{" "}
                Charts plot monitoring run{" "}
                <code className="font-mono-tech">execution_timestamp</code>{" "}
                (UTC when analysis completed), not when original model predictions occurred. Source observation timestamps are not exposed in{" "}
                <code className="font-mono-tech">/history</code> points.
              </p>
              <p>
                Independently executed synthetic demo scenarios reflect controlled evaluation benchmarks rather than longitudinal production drift over wall-clock time.
              </p>
            </div>
          </div>

          {/* Server-Side Query Controls */}
          <SectionCard
            title="Server-Side History Query Controls"
            description="Queries GET /api/v1/models/{model_id}/history with deterministic pagination and version filtering."
          >
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
              <div>
                <label
                  htmlFor="history-model-select"
                  className="block font-medium text-[var(--text-secondary)] mb-1"
                >
                  Model (Server Filter)
                </label>
                <select
                  id="history-model-select"
                  value={effectiveModelId ?? ""}
                  onChange={(e) => {
                    const nextModel = e.target.value || null;
                    setSelectedModelId(nextModel);
                    setLocalVersionFilter("");
                    setPageIndex(0);
                  }}
                  className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 text-xs text-[var(--text-primary)] font-mono-tech"
                >
                  {models.map((m) => (
                    <option key={m.model_id} value={m.model_id}>
                      {m.name} ({m.model_id})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="history-version-select"
                  className="block font-medium text-[var(--text-secondary)] mb-1"
                >
                  Version (Server Filter)
                </label>
                <select
                  id="history-version-select"
                  value={versionFilter}
                  onChange={(e) => {
                    const nextVer = e.target.value;
                    setLocalVersionFilter(nextVer);
                    setSelectedVersionId(nextVer || null);
                    setPageIndex(0);
                  }}
                  className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 text-xs text-[var(--text-primary)] font-mono-tech"
                >
                  <option value="">All versions ({modelVersions.length})</option>
                  {modelVersions.map((v) => (
                    <option key={v.version_id} value={v.version_id}>
                      v{v.version} ({v.version_id})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="history-order-select"
                  className="block font-medium text-[var(--text-secondary)] mb-1"
                >
                  API Page Ordering
                </label>
                <select
                  id="history-order-select"
                  value={sortOrder}
                  onChange={(e) => {
                    setSortOrder(e.target.value as "asc" | "desc");
                    setPageIndex(0);
                  }}
                  className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 text-xs text-[var(--text-primary)] font-mono-tech"
                >
                  <option value="asc">Oldest First (Chronological)</option>
                  <option value="desc">Newest First</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="history-limit-select"
                  className="block font-medium text-[var(--text-secondary)] mb-1"
                >
                  Page Size
                </label>
                <select
                  id="history-limit-select"
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPageIndex(0);
                  }}
                  className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 text-xs text-[var(--text-primary)] font-mono-tech"
                >
                  {[10, 20, 50, 100].map((lim) => (
                    <option key={lim} value={lim}>
                      {lim} runs per page
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </SectionCard>

          {historyQuery.isLoading ? (
            <LoadingSkeleton rows={5} />
          ) : historyQuery.isError ? (
            <ErrorState
              title="Failed to load model history"
              message={
                historyQuery.error instanceof Error
                  ? historyQuery.error.message
                  : "Unable to fetch historical metrics from backend."
              }
              onRetry={() => void historyQuery.refetch()}
            />
          ) : totalRuns === 0 ? (
            <EmptyState
              icon={<History className="h-5 w-5" aria-hidden="true" />}
              title="No historical runs for this selection"
              description={`No persisted monitoring runs match model '${effectiveModelId}'${
                versionFilter ? ` and version '${versionFilter}'` : ""
              }.`}
              actions={
                <Link href="/runs/new">
                  <Button variant="primary" size="sm">
                    Create Monitoring Run
                  </Button>
                </Link>
              }
            />
          ) : (
            <>
              {/* KPI Summary Strip */}
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <MetricCard
                  label="Historical Run Count"
                  value={formatInteger(totalRuns)}
                  subtext={`Showing ${showingStart}–${showingEnd} (${formatInteger(filteredPoints.length)} after page filters)`}
                />
                <MetricCard
                  label="Latest Monitoring Status"
                  value={latestPoint?.overall_status ?? null}
                  delta={
                    latestPoint ? (
                      <StatusBadge status={latestPoint.overall_status} />
                    ) : undefined
                  }
                  unavailableReason="No runs matching loaded-page filters"
                  subtext={
                    latestPoint
                      ? `Run: ${latestPoint.run_id} (${latestPoint.execution_status})`
                      : "Adjust page filters"
                  }
                />
                <MetricCard
                  label="Latest Execution Time"
                  value={
                    latestPoint
                      ? formatTimestamp(latestPoint.execution_timestamp)
                      : null
                  }
                  unavailableReason="No runs matching loaded-page filters"
                  subtext="Monitoring execution UTC timestamp (not observation time)"
                />
                <MetricCard
                  label="Compatible Series"
                  value={formatInteger(partitioned.series.length)}
                  subtext={
                    partitioned.signals.hasUnpartitionableDifference
                      ? "Lines disconnected (contract/config shift)"
                      : partitioned.canConnectAcrossSeries
                        ? "Single compatible baseline"
                        : "Partitioned by version & ref fingerprint"
                  }
                />
              </div>

              {/* Comparability Safeguard Banner (Task 4) */}
              <div
                role="status"
                data-testid="history-comparability-banner"
                className={
                  partitioned.signals.anyWarning ||
                  partitioned.series.length > 1
                    ? "rounded-lg border border-[var(--status-warning)]/50 bg-[var(--status-warning-bg)] p-4 space-y-2 text-xs"
                    : "rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 space-y-1.5 text-xs"
                }
              >
                <div className="flex items-center gap-2 font-semibold text-[var(--text-primary)]">
                  {partitioned.signals.anyWarning ||
                  partitioned.series.length > 1 ? (
                    <AlertTriangle
                      className="h-4 w-4 text-[var(--status-warning)] shrink-0"
                      aria-hidden="true"
                    />
                  ) : (
                    <ShieldAlert
                      className="h-4 w-4 text-[var(--accent-primary)] shrink-0"
                      aria-hidden="true"
                    />
                  )}
                  <span>Historical Comparability Safeguards</span>
                </div>
                <p className="text-[var(--text-primary)] leading-relaxed">
                  {partitioned.partitionExplanation}
                </p>
                {backendWarnings.length > 0 ? (
                  <ul className="list-disc pl-5 space-y-0.5 text-[var(--text-secondary)]">
                    {backendWarnings.map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                ) : null}
                <p className="text-[11px] text-[var(--text-muted)]">
                  DriftLens does not compute percentage changes across incompatible baselines or assert statistical significance from descriptive historical differences.
                </p>
              </div>

              {/* Loaded-Page Filters (Explicitly Page-Scoped) */}
              <SectionCard
                title="Loaded-Page Filters"
                description={`Filters ONLY the ${loadedPoints.length} run(s) loaded on the current page (${showingStart}–${showingEnd} of ${totalRuns}), not unpaged database history.`}
              >
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
                  <div className="relative">
                    <Search
                      className="h-3.5 w-3.5 text-[var(--text-muted)] absolute left-2.5 top-1/2 -translate-y-1/2"
                      aria-hidden="true"
                    />
                    <input
                      type="search"
                      aria-label="Search loaded runs"
                      placeholder="Search run ID, version, fingerprint..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] pl-8 pr-2.5 text-xs text-[var(--text-primary)]"
                    />
                  </div>

                  <label className="flex items-center gap-2">
                    <span className="text-[var(--text-secondary)] shrink-0">
                      Status
                    </span>
                    <select
                      aria-label="Filter loaded runs by status"
                      value={statusFilter}
                      onChange={(e) => setStatusFilter(e.target.value)}
                      className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 text-xs text-[var(--text-primary)]"
                    >
                      <option value="all">All statuses (loaded page)</option>
                      {ALL_STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="flex items-center gap-2">
                    <span className="text-[var(--text-secondary)] shrink-0">
                      From (UTC)
                    </span>
                    <input
                      type="date"
                      aria-label="Filter loaded runs from execution date"
                      value={dateFrom}
                      onChange={(e) => setDateFrom(e.target.value)}
                      className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 text-xs text-[var(--text-primary)] font-mono-tech"
                    />
                  </label>

                  <label className="flex items-center gap-2">
                    <span className="text-[var(--text-secondary)] shrink-0">
                      To (UTC)
                    </span>
                    <input
                      type="date"
                      aria-label="Filter loaded runs to execution date"
                      value={dateTo}
                      onChange={(e) => setDateTo(e.target.value)}
                      className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 text-xs text-[var(--text-primary)] font-mono-tech"
                    />
                  </label>
                </div>

                {hasLoadedFilters ? (
                  <div className="mt-3 flex items-center justify-between text-xs text-[var(--text-secondary)]">
                    <span>
                      Page filter active: showing{" "}
                      <strong className="text-[var(--text-primary)]">
                        {filteredPoints.length}
                      </strong>{" "}
                      of {loadedPoints.length} loaded runs on this page.
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        setStatusFilter("all");
                        setDateFrom("");
                        setDateTo("");
                        setSearchQuery("");
                      }}
                    >
                      Clear Page Filters
                    </Button>
                  </div>
                ) : null}
              </SectionCard>

              {filteredPoints.length === 0 ? (
                <EmptyState
                  title="No runs match current page filters"
                  description="Clear the loaded-page status or date filters, or browse another page."
                />
              ) : (
                <>
                  {/* Historical Trend Charts (Task 3) */}
                  <div className="grid gap-6 lg:grid-cols-2">
                    <div data-testid="history-performance-chart" className="space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[var(--text-secondary)]">
                          Performance / Failure Metric
                        </span>
                        <select
                          aria-label="Select historical performance metric"
                          value={perfMetric}
                          onChange={(e) =>
                            setPerfMetric(e.target.value as HistoricalMetricKey)
                          }
                          className="h-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 text-xs text-[var(--text-primary)]"
                        >
                          {PERFORMANCE_METRIC_OPTIONS.map((k) => (
                            <option key={k} value={k}>
                              {HISTORICAL_METRICS_META[k].label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <ScientificChart
                        title={`${perfMeta.label} Over Execution Time`}
                        subtitle={perfMeta.description}
                        traces={perfTraces}
                        height={300}
                        isEmpty={perfTraces.length === 0}
                        emptyTitle={`${perfMeta.label} unavailable`}
                        emptyMessage="All displayed runs are unlabeled or lack eligible support for this metric."
                        layout={{
                          xaxis: { title: { text: "Execution Timestamp (UTC)" } },
                          yaxis: {
                            title: { text: perfMeta.yAxisTitle },
                            ...(perfMeta.range ? { range: perfMeta.range } : {}),
                          },
                        }}
                        tabularAlternative={renderMetricTableAlt(perfMetric)}
                        footerNote="Null observations remain unplotted (connectgaps: false); separate series denote distinct version/reference baselines."
                      />
                    </div>

                    <div data-testid="history-calibration-drift-chart" className="space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[var(--text-secondary)]">
                          Calibration / Drift / Coverage Metric
                        </span>
                        <select
                          aria-label="Select historical calibration or drift metric"
                          value={secondaryMetric}
                          onChange={(e) =>
                            setSecondaryMetric(e.target.value as HistoricalMetricKey)
                          }
                          className="h-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 text-xs text-[var(--text-primary)]"
                        >
                          {SECONDARY_METRIC_OPTIONS.map((k) => (
                            <option key={k} value={k}>
                              {HISTORICAL_METRICS_META[k].label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <ScientificChart
                        title={`${secondaryMeta.label} Over Execution Time`}
                        subtitle={secondaryMeta.description}
                        traces={secondaryTraces}
                        height={300}
                        isEmpty={secondaryTraces.length === 0}
                        emptyTitle={`${secondaryMeta.label} unavailable`}
                        emptyMessage="No evaluated measurements recorded on the current page."
                        layout={{
                          xaxis: { title: { text: "Execution Timestamp (UTC)" } },
                          yaxis: {
                            title: { text: secondaryMeta.yAxisTitle },
                            ...(secondaryMeta.range
                              ? { range: secondaryMeta.range }
                              : {}),
                          },
                        }}
                        tabularAlternative={renderMetricTableAlt(secondaryMetric)}
                        footerNote="ECE uses probability scale (adaptive range); Drift Share and Label Coverage span 0–100%."
                      />
                    </div>
                  </div>

                  {/* Authoritative Alert Severity History (Task 6) */}
                  <div data-testid="history-alert-chart">
                    <ScientificChart
                      title="Authoritative Alert Severity History"
                      subtitle="Complete per-run severity totals from DuckDB run_metrics (not derived from truncated alert lists)."
                      traces={alertSeverityTraces}
                      height={290}
                      layout={{
                        barmode: "stack",
                        xaxis: { title: { text: "Run (Execution UTC)", standoff: 14 }, tickangle: -25 },
                        yaxis: { title: { text: "Alert Count (Integer)" } },
                        margin: { b: 105 },
                      }}
                      tabularAlternative={alertTableAlt}
                      footerNote="Caveat: Higher alert count does not automatically prove worse model performance. Alert volume depends on configuration thresholds, overlapping slices, and heuristic sensitivity (including stable synthetic slice variance)."
                    />
                  </div>

                  {/* Paginated Monitoring Run Table (Task 5 + Task 7) */}
                  <SectionCard
                    title="Persisted Monitoring Runs"
                    description={`Page ${pageIndex + 1} of ${totalPages} (${showingStart}–${showingEnd} of ${totalRuns} total runs for ${effectiveModelId}).`}
                  >
                    <div className="space-y-4" data-testid="history-runs-table">
                      <div
                        role="note"
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/40 px-3 py-2 text-[11px] text-[var(--text-secondary)]"
                      >
                        <strong className="text-[var(--text-primary)]">
                          Report Export Privacy Notice:
                        </strong>{" "}
                        Sanitized JSON exports strip <code className="font-mono-tech">record_id</code> fields and preserve null metrics, schema versions, and severity totals; however, aggregate and slice-level distributions may remain sensitive and are not guaranteed fully anonymized.
                      </div>

                      <DataTable
                        columns={runColumns}
                        rows={filteredPoints}
                        rowKey={(pt) => pt.run_id}
                      />

                      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-subtle)] pt-3 text-xs">
                        <span className="font-mono-tech text-[var(--text-secondary)]">
                          Total persisted runs: {formatInteger(totalRuns)} · Page{" "}
                          {pageIndex + 1} / {totalPages}
                        </span>
                        <div className="flex items-center gap-2">
                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            disabled={pageIndex === 0}
                            onClick={() =>
                              setPageIndex((p) => Math.max(0, p - 1))
                            }
                          >
                            <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                            Previous
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            disabled={(pageIndex + 1) * pageSize >= totalRuns}
                            onClick={() => setPageIndex((p) => p + 1)}
                          >
                            Next
                            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                          </Button>
                        </div>
                      </div>
                    </div>
                  </SectionCard>
                </>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
