"use client";

import React, { useMemo, useState } from "react";
import type { PlotlyTrace } from "plotly.js-dist-min";
import { Info } from "lucide-react";
import {
  AnalyticalAvailabilityPanel,
  DistributionComparison,
  EvidenceDetails,
  FilterableDataTable,
  MetricDefinitionTooltip,
  NoDataChartState,
  ScientificChart,
} from "@/components/charts";
import { RunWorkspaceShell } from "@/components/monitoring/RunWorkspaceShell";
import type { DataTableColumn } from "@/components/shared/DataTable";
import { MetricCard } from "@/components/shared/MetricCard";
import { MetricDelta } from "@/components/shared/MetricDelta";
import { SectionCard } from "@/components/shared/SectionCard";
import { UnavailableMetric } from "@/components/shared/UnavailableMetric";
import {
  DRIFT_SEVERITY_RANK,
  DRIFT_STATUS_LABEL,
  formatPValue,
  getFeatureMetricNumber,
} from "@/lib/analytics/helpers";
import { getChartPalette } from "@/lib/charts/theme";
import {
  formatInteger,
  formatNumber,
  formatPercent,
} from "@/lib/formatters/metrics";
import type {
  DriftStatus,
  FeatureDriftResult,
  MonitoringRunDetail,
} from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";
import { useTheme } from "@/providers/ThemeProvider";

function DriftStatusPill({ status }: { status: string }) {
  const label = DRIFT_STATUS_LABEL[status as DriftStatus] ?? status;
  const colorVar =
    status === "significant_drift"
      ? "var(--status-critical)"
      : status === "moderate_drift"
        ? "var(--status-warning)"
        : status === "stable"
          ? "var(--status-healthy)"
          : "var(--status-unavailable)";
  const bgVar =
    status === "significant_drift"
      ? "var(--status-critical-bg)"
      : status === "moderate_drift"
        ? "var(--status-warning-bg)"
        : status === "stable"
          ? "var(--status-healthy-bg)"
          : "var(--status-unavailable-bg)";

  return (
    <span
      style={{ color: colorVar, backgroundColor: bgVar }}
      className="inline-flex items-center rounded px-2 py-0.5 text-[11px] font-medium border border-current/20 whitespace-nowrap"
    >
      {label}
    </span>
  );
}

function asStringArray(val: unknown): string[] {
  return Array.isArray(val) ? val.map((v) => String(v)) : [];
}

function FeatureDetailPanel({ feature }: { feature: FeatureDriftResult }) {
  const isNum = feature.feature_type === "numerical";
  const psi = getFeatureMetricNumber(feature, "psi");
  const js = getFeatureMetricNumber(feature, "jensen_shannon_distance");
  const ks = getFeatureMetricNumber(feature, "ks_statistic");
  const ksP = getFeatureMetricNumber(feature, "ks_p_value");
  const wass = getFeatureMetricNumber(feature, "wasserstein_distance");
  const normWass = getFeatureMetricNumber(feature, "normalized_wasserstein");
  const chi2 = getFeatureMetricNumber(feature, "chi2_statistic");
  const chi2P = getFeatureMetricNumber(feature, "chi2_p_value");
  const chi2Met = feature.metrics.chi2_assumptions_met;
  const unseenCount = getFeatureMetricNumber(feature, "unseen_category_count");
  const unseenFreq = getFeatureMetricNumber(feature, "unseen_category_frequency");
  const unseenList = asStringArray(feature.metrics.unseen_categories);
  const disappearedList = asStringArray(feature.metrics.disappeared_categories);
  const rareList = asStringArray(feature.metrics.rare_categories);
  const effectiveBins = getFeatureMetricNumber(feature, "effective_bins");
  const ool = getFeatureMetricNumber(feature, "out_of_range_low_count");
  const ooh = getFeatureMetricNumber(feature, "out_of_range_high_count");

  return (
    <SectionCard
      title={`Selected Feature Evidence — ${feature.feature_name}`}
      description={`Type: ${feature.feature_type} · Primary Test: ${feature.primary_test_name ?? "None / Unavailable"}`}
      actions={<DriftStatusPill status={feature.status} />}
    >
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3">
            <div className="text-[var(--text-muted)]">Valid Counts (Ref / Cur)</div>
            <div className="mt-1 font-mono-tech font-semibold text-[var(--text-primary)]">
              {formatInteger(feature.reference_count)} /{" "}
              {formatInteger(feature.current_count)}
            </div>
            <div className="text-[11px] font-mono-tech text-[var(--text-secondary)]">
              Missing: {formatInteger(feature.reference_missing_count)} /{" "}
              {formatInteger(feature.current_missing_count)}
            </div>
          </div>

          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3">
            <div className="text-[var(--text-muted)] flex items-center gap-1">
              <span>PSI</span>
              <MetricDefinitionTooltip metricKey="psi" />
            </div>
            <div className="mt-1 font-mono-tech font-semibold text-[var(--text-primary)]">
              {psi !== null ? formatNumber(psi, 4) : <UnavailableMetric />}
            </div>
            <div className="text-[11px] text-[var(--text-secondary)]">
              Severity: <span className="font-mono-tech">{feature.severity}</span>
            </div>
          </div>

          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3">
            <div className="text-[var(--text-muted)] flex items-center gap-1">
              <span>Jensen-Shannon [0, 1]</span>
              <MetricDefinitionTooltip metricKey="js" />
            </div>
            <div className="mt-1 font-mono-tech font-semibold text-[var(--text-primary)]">
              {js !== null ? formatNumber(js, 4) : <UnavailableMetric />}
            </div>
            <div className="text-[11px] text-[var(--text-secondary)]">
              Practical effect:{" "}
              <span className="font-mono-tech">
                {feature.is_practically_significant ? "Triggered" : "Below threshold"}
              </span>
            </div>
          </div>

          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3">
            <div className="text-[var(--text-muted)] flex items-center gap-1">
              <span>Raw / BH Adjusted p-value</span>
              <MetricDefinitionTooltip metricKey="bh_p" />
            </div>
            <div className="mt-1 font-mono-tech font-semibold text-[var(--text-primary)]">
              {formatPValue(feature.raw_p_value)} /{" "}
              {formatPValue(feature.adjusted_p_value)}
            </div>
            <div className="text-[11px] text-[var(--text-secondary)]">
              FDR Significant:{" "}
              <span className="font-mono-tech">
                {feature.is_statistically_significant === null ||
                feature.is_statistically_significant === undefined
                  ? "Unavailable"
                  : feature.is_statistically_significant
                    ? "Yes"
                    : "No"}
              </span>
            </div>
          </div>
        </div>

        {/* Strict type-specific statistical breakdown */}
        {isNum ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/30 p-3">
              <div className="text-[var(--text-muted)] flex items-center gap-1">
                <span>KS Statistic (p-val)</span>
                <MetricDefinitionTooltip metricKey="ks" />
              </div>
              <div className="mt-1 font-mono-tech text-[var(--text-primary)]">
                {ks !== null ? formatNumber(ks, 4) : "Unavailable"} (
                {formatPValue(ksP)})
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/30 p-3">
              <div className="text-[var(--text-muted)] flex items-center gap-1">
                <span>Wasserstein (Raw / Norm)</span>
                <MetricDefinitionTooltip metricKey="wasserstein" />
              </div>
              <div className="mt-1 font-mono-tech text-[var(--text-primary)]">
                {wass !== null ? formatNumber(wass, 4) : "Unavailable"} /{" "}
                {normWass !== null ? formatNumber(normWass, 4) : "Unavailable"}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/30 p-3">
              <div className="text-[var(--text-muted)]">Effective Quantile Bins</div>
              <div className="mt-1 font-mono-tech text-[var(--text-primary)]">
                {effectiveBins !== null ? formatInteger(effectiveBins) : "Unavailable"}
                {feature.metrics.is_constant_reference === true
                  ? " (constant ref)"
                  : ""}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/30 p-3">
              <div className="text-[var(--text-muted)]">Out-of-Range (Low / High)</div>
              <div className="mt-1 font-mono-tech text-[var(--text-primary)]">
                {formatInteger(ool)} / {formatInteger(ooh)}
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3 text-xs">
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/30 p-3">
                <div className="text-[var(--text-muted)] flex items-center gap-1">
                  <span>Chi-Square Stat (p-val)</span>
                  <MetricDefinitionTooltip metricKey="chi2" />
                </div>
                <div className="mt-1 font-mono-tech text-[var(--text-primary)]">
                  {chi2 !== null ? formatNumber(chi2, 4) : "Unavailable"} (
                  {formatPValue(chi2P)})
                </div>
                <div className="text-[11px] text-[var(--text-secondary)]">
                  Assumptions met:{" "}
                  <span className="font-mono-tech">
                    {typeof chi2Met === "boolean" ? (chi2Met ? "Yes" : "No") : "N/A"}
                  </span>
                </div>
              </div>

              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/30 p-3">
                <div className="text-[var(--text-muted)]">Union Categories</div>
                <div className="mt-1 font-mono-tech text-[var(--text-primary)]">
                  {formatInteger(getFeatureMetricNumber(feature, "category_count"))}
                </div>
                <div className="text-[11px] text-[var(--text-secondary)]">
                  Rare (&lt;1%): {rareList.length}
                </div>
              </div>

              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/30 p-3">
                <div className="text-[var(--text-muted)]">Unseen Categories</div>
                <div className="mt-1 font-mono-tech text-[var(--text-primary)]">
                  {formatInteger(unseenCount)} (
                  {formatPercent(unseenFreq, { decimals: 2 })})
                </div>
                <div className="text-[11px] text-[var(--text-secondary)]">
                  Disappeared: {disappearedList.length}
                </div>
              </div>
            </div>

            {unseenList.length > 0 || disappearedList.length > 0 ? (
              <div className="grid gap-3 sm:grid-cols-2 text-xs">
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-2.5">
                  <span className="font-medium text-[var(--text-secondary)]">
                    New / Unseen in Current:{" "}
                  </span>
                  <span className="font-mono-tech text-[var(--text-primary)]">
                    {unseenList.length > 0 ? unseenList.join(", ") : "None"}
                  </span>
                </div>
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-2.5">
                  <span className="font-medium text-[var(--text-secondary)]">
                    Absent from Current:{" "}
                  </span>
                  <span className="font-mono-tech text-[var(--text-primary)]">
                    {disappearedList.length > 0 ? disappearedList.join(", ") : "None"}
                  </span>
                </div>
              </div>
            ) : null}
          </div>
        )}

        <NoDataChartState
          title="Per-Feature Histogram Bins Not Persisted"
          reason="The DriftLens persisted analytical report stores summary drift statistics (PSI, KS, Wasserstein, JS distance, Chi-square, and out-of-range counts) without exporting raw sample arrays or per-bin frequencies for individual input features. Distributions are never reconstructed from summary PSI values."
          className="min-h-[120px] py-4"
        />

        <EvidenceDetails
          reasons={feature.reasons}
          warnings={feature.warnings}
          limitations={feature.limitations}
        />
      </div>
    </SectionCard>
  );
}

function DriftContent({ run }: { run: MonitoringRunDetail }) {
  const { theme } = useTheme();
  const colors = getChartPalette(theme);
  const drift = run.report.input_drift;
  const mm = run.report.model_monitoring;

  const features = useMemo(() => drift?.feature_results ?? [], [drift]);

  const sortedBySeverity = useMemo(
    () =>
      [...features].sort((a, b) => {
        const rankDiff =
          DRIFT_SEVERITY_RANK[b.severity] - DRIFT_SEVERITY_RANK[a.severity];
        if (rankDiff !== 0) return rankDiff;
        return a.feature_name.localeCompare(b.feature_name);
      }),
    [features]
  );

  const [selectedFeatureName, setSelectedFeatureName] = useState<string>("");
  const activeFeature = useMemo(() => {
    const found = features.find((f) => f.feature_name === selectedFeatureName);
    return found ?? sortedBySeverity[0] ?? null;
  }, [features, selectedFeatureName, sortedBySeverity]);

  const numCount = useMemo(
    () => features.filter((f) => f.feature_type === "numerical").length,
    [features]
  );
  const catCount = useMemo(
    () => features.filter((f) => f.feature_type === "categorical").length,
    [features]
  );
  const unavailableCount =
    (drift?.insufficient_data_count ?? 0) + (drift?.unavailable_features ?? 0);

  const psiTraces: PlotlyTrace[] = useMemo(() => {
    const evaluated = sortedBySeverity.filter(
      (f) => getFeatureMetricNumber(f, "psi") !== null
    );
    if (evaluated.length === 0) return [];

    return [
      {
        type: "bar",
        name: "PSI",
        x: evaluated.map((f) => f.feature_name),
        y: evaluated.map((f) => getFeatureMetricNumber(f, "psi")),
        marker: {
          color: evaluated.map((f) =>
            f.status === "significant_drift"
              ? colors.critical
              : f.status === "moderate_drift"
                ? colors.warning
                : colors.currentSeries
          ),
        },
        hovertemplate: "%{x}<br>PSI: %{y:.4f}<extra></extra>",
      },
      {
        type: "bar",
        name: "JS Distance [0,1]",
        x: evaluated.map((f) => f.feature_name),
        y: evaluated.map((f) =>
          getFeatureMetricNumber(f, "jensen_shannon_distance")
        ),
        marker: { color: colors.reference },
        hovertemplate: "%{x}<br>JS Dist: %{y:.4f}<extra></extra>",
      },
    ];
  }, [sortedBySeverity, colors]);

  const psiChartTable = (
    <table className="w-full border-collapse text-xs">
      <thead>
        <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
          <th scope="col" className="py-1.5 px-2 text-left">Feature</th>
          <th scope="col" className="py-1.5 px-2 text-left">Type</th>
          <th scope="col" className="py-1.5 px-2 text-right">PSI</th>
          <th scope="col" className="py-1.5 px-2 text-right">JS Distance</th>
          <th scope="col" className="py-1.5 px-2 text-left">Status</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-[var(--border-subtle)] font-mono-tech">
        {sortedBySeverity.map((f) => (
          <tr key={f.feature_name}>
            <td className="py-1.5 px-2 text-left text-[var(--text-primary)]">{f.feature_name}</td>
            <td className="py-1.5 px-2 text-left font-sans">{f.feature_type}</td>
            <td className="py-1.5 px-2 text-right">{formatNumber(getFeatureMetricNumber(f, "psi"), 4)}</td>
            <td className="py-1.5 px-2 text-right">{formatNumber(getFeatureMetricNumber(f, "jensen_shannon_distance"), 4)}</td>
            <td className="py-1.5 px-2 text-left font-sans">{f.status}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );

  const columns: DataTableColumn<FeatureDriftResult>[] = [
    {
      key: "feature_name",
      header: "Feature",
      render: (row) => (
        <button
          type="button"
          onClick={() => setSelectedFeatureName(row.feature_name)}
          className={cn(
            "font-mono-tech text-left font-medium hover:underline cursor-pointer",
            activeFeature?.feature_name === row.feature_name
              ? "text-[var(--accent-primary)] underline"
              : "text-[var(--text-primary)]"
          )}
        >
          {row.feature_name}
        </button>
      ),
    },
    {
      key: "feature_type",
      header: "Type",
      render: (row) => (
        <span className="rounded bg-[var(--bg-elevated)] px-1.5 py-0.5 text-[10px] font-mono-tech text-[var(--text-secondary)]">
          {row.feature_type}
        </span>
      ),
    },
    {
      key: "status",
      header: "Drift Status",
      render: (row) => <DriftStatusPill status={row.status} />,
    },
    {
      key: "psi",
      header: "PSI",
      align: "right",
      render: (row) => formatNumber(getFeatureMetricNumber(row, "psi"), 4),
    },
    {
      key: "js",
      header: "JS Dist",
      align: "right",
      render: (row) =>
        formatNumber(getFeatureMetricNumber(row, "jensen_shannon_distance"), 4),
    },
    {
      key: "primary_stat",
      header: "Primary Test (KS / Chi²)",
      align: "right",
      render: (row) => {
        if (row.feature_type === "numerical") {
          const ks = getFeatureMetricNumber(row, "ks_statistic");
          return ks !== null ? `KS ${formatNumber(ks, 4)}` : "Unavailable";
        }
        const chi2 = getFeatureMetricNumber(row, "chi2_statistic");
        return chi2 !== null ? `Chi² ${formatNumber(chi2, 4)}` : "Unavailable";
      },
    },
    {
      key: "adj_p",
      header: "BH Adj p",
      align: "right",
      render: (row) => formatPValue(row.adjusted_p_value),
    },
    {
      key: "severity",
      header: "Severity",
      render: (row) => (
        <span className="font-mono-tech uppercase text-[11px] text-[var(--text-secondary)]">
          {row.severity}
        </span>
      ),
    },
  ];

  const predDrift = mm.prediction_drift;
  const probDrift = mm.probability_drift;
  const confDrift = mm.confidence_drift;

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
          <strong className="text-[var(--text-primary)]">
            Scientific Caveat:
          </strong>{" "}
          Statistical covariate or output drift measures distributional changes between reference and current data. Absence of detected drift does <strong>not</strong> establish model reliability (concept or outcome-relationship shifts can degrade performance with zero input drift).
        </span>
      </div>

      {!drift ? (
        <NoDataChartState
          title="Input Drift Evaluation Unavailable"
          reason="Input drift analysis was blocked by data quality validation or not computed for this run."
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <MetricCard
              label="Dataset Drift Status"
              value={DRIFT_STATUS_LABEL[drift.dataset_status as DriftStatus] ?? String(drift.dataset_status)}
              subtext={`Evaluated: ${formatInteger(drift.evaluated_features)} / ${formatInteger(drift.total_features)} features`}
            />
            <MetricCard
              label="Flagged Features"
              value={`${formatInteger(drift.drifted_features)} / ${formatInteger(drift.evaluated_features)}`}
              subtext={`Significant: ${formatInteger(drift.significant_drift_count ?? 0)} · Moderate: ${formatInteger(drift.moderate_drift_count ?? 0)}`}
            />
            <MetricCard
              label="Drift Share"
              value={formatPercent(drift.drift_share, { decimals: 1 })}
              subtext={`Evaluation coverage: ${formatPercent(drift.evaluation_coverage, { decimals: 1 })}`}
            />
            <MetricCard
              label="Feature Breakdown"
              value={`${formatInteger(numCount)} Num / ${formatInteger(catCount)} Cat`}
              subtext="Strictly typed metric applicability per feature."
            />
            <MetricCard
              label="Unavailable Features"
              value={formatInteger(unavailableCount)}
              subtext="Insufficient samples or high cardinality exclusions."
            />
          </div>

          <ScientificChart
            title="Feature-Level Effect Sizes (PSI & Jensen-Shannon Distance)"
            subtitle="Descriptive drift magnitudes across evaluated input features (ordered by severity). PSI >= 0.10 moderate, >= 0.25 significant."
            traces={psiTraces}
            height={280}
            isEmpty={psiTraces.length === 0}
            emptyMessage="No evaluated input feature metrics available to chart."
            tabularAlternative={psiChartTable}
            footerNote="PSI and Jensen-Shannon distance measure bounded/descriptive shifts without applying significance p-value adjustment; hypothesis-test correction applies separately via Benjamini-Hochberg FDR."
          />

          <SectionCard
            title="Feature Drift Evidence Table"
            description="Select any feature row to inspect type-specific test statistics, BH-adjusted p-values, missing counts, warnings, and limitations."
          >
            <FilterableDataTable
              rows={sortedBySeverity}
              columns={columns}
              rowKey={(r) => r.feature_name}
              searchPlaceholder="Search features..."
              matchesSearch={(row, q) =>
                row.feature_name.toLowerCase().includes(q)
              }
              filterLabel="Feature / Status"
              filterOptions={[
                { label: "Numerical only", value: "numerical" },
                { label: "Categorical only", value: "categorical" },
                { label: "Drifted only", value: "drifted" },
                { label: "Stable only", value: "stable" },
              ]}
              matchesFilter={(row, val) => {
                if (val === "numerical" || val === "categorical") {
                  return row.feature_type === val;
                }
                if (val === "drifted") return row.drift_detected;
                if (val === "stable") return row.status === "stable";
                return true;
              }}
              sortOptions={[
                {
                  key: "severity",
                  label: "Severity",
                  compare: (a, b) =>
                    DRIFT_SEVERITY_RANK[b.severity] -
                    DRIFT_SEVERITY_RANK[a.severity],
                },
                {
                  key: "psi",
                  label: "PSI",
                  compare: (a, b) =>
                    (getFeatureMetricNumber(b, "psi") ?? -1) -
                    (getFeatureMetricNumber(a, "psi") ?? -1),
                },
                {
                  key: "js",
                  label: "JS Distance",
                  compare: (a, b) =>
                    (getFeatureMetricNumber(b, "jensen_shannon_distance") ?? -1) -
                    (getFeatureMetricNumber(a, "jensen_shannon_distance") ?? -1),
                },
                {
                  key: "name",
                  label: "Feature Name",
                  compare: (a, b) =>
                    a.feature_name.localeCompare(b.feature_name),
                },
              ]}
            />
          </SectionCard>

          {activeFeature ? <FeatureDetailPanel feature={activeFeature} /> : null}
        </>
      )}

      {/* Model Output Drift (Explicitly Separate from Input Feature Drift) */}
      <SectionCard
        title="Model-Output Drift (Predictions, Probabilities & Confidence)"
        description="Evaluated across the model-output hypothesis family independently of input-feature drift. Prediction shift alone does not confirm performance degradation."
      >
        <div className="space-y-6">
          <div className="grid gap-4 lg:grid-cols-3 text-xs">
            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[var(--text-primary)]">
                  Predicted Class Drift
                </span>
                <span className="font-mono-tech text-[11px] text-[var(--text-secondary)]">
                  {predDrift?.status ?? "unavailable"}
                </span>
              </div>
              {predDrift && predDrift.status === "available" ? (
                <div className="space-y-1 font-mono-tech">
                  <div>
                    Pos Rate (Ref / Cur):{" "}
                    {formatPercent(predDrift.reference_positive_rate, { decimals: 2 })} /{" "}
                    {formatPercent(predDrift.current_positive_rate, { decimals: 2 })}
                  </div>
                  <div>
                    Diff:{" "}
                    {predDrift.positive_rate_diff != null ? (
                      <MetricDelta
                        value={predDrift.positive_rate_diff * 100}
                        unit="pp"
                      />
                    ) : (
                      "Unavailable"
                    )}
                  </div>
                  <div>
                    PSI: {formatNumber(predDrift.psi, 4)} · JS:{" "}
                    {formatNumber(predDrift.jensen_shannon_distance, 4)}
                  </div>
                  <div>
                    Chi² adj p: {formatPValue(predDrift.adjusted_p_value)}
                  </div>
                </div>
              ) : (
                <UnavailableMetric reason="Predictions unavailable under current monitoring mode" />
              )}
            </div>

            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[var(--text-primary)]">
                  Positive-Class Probability Drift
                </span>
                <span className="font-mono-tech text-[11px] text-[var(--text-secondary)]">
                  {probDrift?.status ?? "unavailable"}
                </span>
              </div>
              {probDrift && probDrift.status === "available" ? (
                <div className="space-y-1 font-mono-tech">
                  <div>
                    KS: {formatNumber(probDrift.ks_statistic, 4)} (adj p:{" "}
                    {formatPValue(probDrift.adjusted_p_value)})
                  </div>
                  <div>
                    PSI: {formatNumber(probDrift.psi, 4)} · JS:{" "}
                    {formatNumber(probDrift.jensen_shannon_distance, 4)}
                  </div>
                  <div>
                    Wasserstein: {formatNumber(probDrift.wasserstein_distance, 4)}
                  </div>
                </div>
              ) : (
                <UnavailableMetric reason="Probability column unavailable" />
              )}
            </div>

            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[var(--text-primary)] inline-flex items-center gap-1">
                  Predicted-Class Confidence Drift
                  <MetricDefinitionTooltip metricKey="confidence" />
                </span>
                <span className="font-mono-tech text-[11px] text-[var(--text-secondary)]">
                  {confDrift?.status ?? "unavailable"}
                </span>
              </div>
              {confDrift && confDrift.status === "available" ? (
                <div className="space-y-1 font-mono-tech">
                  <div>
                    KS: {formatNumber(confDrift.ks_statistic, 4)} (adj p:{" "}
                    {formatPValue(confDrift.adjusted_p_value)})
                  </div>
                  <div>
                    PSI: {formatNumber(confDrift.psi, 4)} · JS:{" "}
                    {formatNumber(confDrift.jensen_shannon_distance, 4)}
                  </div>
                  <div>
                    Wasserstein: {formatNumber(confDrift.wasserstein_distance, 4)}
                  </div>
                </div>
              ) : (
                <UnavailableMetric reason="Predicted-class confidence unavailable" />
              )}
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <DistributionComparison
              title="Positive-Class Probability Quantile Profile"
              subtitle="Reference vs current summary quantiles [min, q10, q25, median, mean, q75, q90, max]."
              referenceSummary={probDrift?.reference_summary}
              currentSummary={probDrift?.current_summary}
              footerNote="Summarized directly from persisted OutputDistributionSummary fields."
            />
            <DistributionComparison
              title="Predicted-Class Confidence Quantile Profile"
              subtitle="Confidence = p for predicted positive labels and 1 - p for predicted negative labels."
              referenceSummary={confDrift?.reference_summary}
              currentSummary={confDrift?.current_summary}
              footerNote="Distinct from max(p, 1-p) when supplied predictions use custom thresholds."
            />
          </div>
        </div>
      </SectionCard>

      <AnalyticalAvailabilityPanel
        availability={run.report.analytical_availability}
        filterKeys={[
          "data_quality",
          "input_drift",
          "prediction_drift",
          "probability_drift",
          "confidence_drift",
        ]}
      />
    </div>
  );
}

export function DriftExplorerView({ runId }: { runId: string }) {
  return (
    <RunWorkspaceShell
      runId={runId}
      pageTitle="Data Drift Explorer"
      pageDescription="Statistical covariate and model-output drift analysis using KS, PSI, Wasserstein, Jensen-Shannon, Chi-square, and Benjamini-Hochberg FDR correction."
    >
      {(run) => <DriftContent run={run} />}
    </RunWorkspaceShell>
  );
}
