"use client";

import React, { useMemo, useState } from "react";
import type { PlotlyTrace } from "plotly.js-dist-min";
import { Info, ShieldAlert } from "lucide-react";
import {
  AnalyticalAvailabilityPanel,
  ConfidenceIntervalDisplay,
  ConfusionMatrix,
  EvidenceDetails,
  FilterableDataTable,
  MetricDefinitionTooltip,
  NoDataChartState,
  ScientificChart,
  SupportIndicator,
} from "@/components/charts";
import { RunWorkspaceShell } from "@/components/monitoring/RunWorkspaceShell";
import type { DataTableColumn } from "@/components/shared/DataTable";
import { MetricCard } from "@/components/shared/MetricCard";
import { MetricDelta } from "@/components/shared/MetricDelta";
import { SectionCard } from "@/components/shared/SectionCard";
import { UnavailableMetric } from "@/components/shared/UnavailableMetric";
import {
  SLICE_CRITERIA_META,
  SLICE_SUPPORT_LABELS,
  type SortedSliceEntry,
  sortSlicesByCriterion,
} from "@/lib/analytics/helpers";
import { getChartPalette } from "@/lib/charts/theme";
import {
  formatInteger,
  formatNumber,
  formatPercent,
  formatPercentagePoints,
} from "@/lib/formatters/metrics";
import type {
  MonitoringRunDetail,
  SliceEvaluationResult,
  SliceRankingCriterion,
} from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";
import { useTheme } from "@/providers/ThemeProvider";

function formatSliceConditions(ev: SliceEvaluationResult): string {
  return ev.slice_def.conditions
    .map((c) => {
      if (c.operator === "eq") return `${c.feature_name} == ${String(c.value)}`;
      if (c.operator === "is_missing") return `${c.feature_name} IS MISSING`;
      const left = c.lower_open ? "(-∞" : `${c.include_lower ? "[" : "("}${c.lower_bound ?? ""}`;
      const right = c.upper_open ? "+∞)" : `${c.upper_bound ?? ""}${c.include_upper ? "]" : ")"}`;
      return `${c.feature_name} ∈ ${left}, ${right}`;
    })
    .join(" AND ");
}

function SelectedSliceDetail({ slice }: { slice: SliceEvaluationResult }) {
  const refAcc = slice.reference_performance?.accuracy ?? null;
  const curAcc = slice.current_performance?.accuracy ?? null;
  const accDeltaPp =
    refAcc !== null && curAcc !== null ? (curAcc - refAcc) * 100 : null;
  const refF1 = slice.reference_performance?.f1_score ?? null;
  const curF1 = slice.current_performance?.f1_score ?? null;
  const overallGapPp =
    slice.overall_accuracy_gap != null ? slice.overall_accuracy_gap * 100 : null;
  const compGapPp =
    slice.complement_accuracy_gap != null
      ? slice.complement_accuracy_gap * 100
      : null;

  const sf = slice.current_silent_failures;
  const drift = slice.within_slice_drift_summary;

  return (
    <SectionCard
      title={`Selected Slice Detail — ${slice.slice_def.name}`}
      description={`Condition: ${formatSliceConditions(slice)} · Origin: ${slice.slice_def.origin}`}
      actions={
        <SupportIndicator
          status={slice.support_status}
          sampleCount={slice.current_total_records}
          label="Cur n"
        />
      }
    >
      <div className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard
            label="Records (Ref / Cur)"
            value={`${formatInteger(slice.reference_total_records)} / ${formatInteger(slice.current_total_records)}`}
            subtext={`Share: ${formatPercent(slice.population_shift.reference_share, { decimals: 2 })} -> ${formatPercent(slice.population_shift.current_share, { decimals: 2 })} (${formatPercentagePoints(slice.population_shift.share_diff_pp, { decimals: 2 })})`}
          />
          <MetricCard
            label="Current Slice Accuracy"
            value={
              curAcc !== null ? formatPercent(curAcc, { decimals: 2 }) : null
            }
            unavailableReason="Insufficient labeled samples in current slice"
            delta={
              accDeltaPp !== null ? (
                <MetricDelta value={accDeltaPp} unit="pp" higherIsBetter />
              ) : undefined
            }
            subtext={
              refAcc !== null
                ? `Ref slice accuracy: ${formatPercent(refAcc, { decimals: 2 })} (${formatNumber(refAcc, 4)})`
                : "Reference slice accuracy unavailable"
            }
          />
          <MetricCard
            label="Gap vs Overall / Complement"
            value={
              overallGapPp !== null
                ? formatPercentagePoints(overallGapPp, { decimals: 2 })
                : null
            }
            unavailableReason="Overall or slice accuracy unavailable"
            subtext={
              compGapPp !== null
                ? `Complement gap: ${formatPercentagePoints(compGapPp, { decimals: 2 })} · Error share: ${formatPercent(slice.error_contribution_share, { decimals: 2 })}`
                : `Error share: ${formatPercent(slice.error_contribution_share, { decimals: 2 })}`
            }
          />
          <MetricCard
            label="Slice F1 & High-Conf Errors"
            value={curF1 !== null ? formatNumber(curF1, 4) : null}
            unavailableReason="F1 unavailable for slice"
            subtext={
              sf && sf.high_confidence_labeled_records > 0
                ? `Ref F1: ${formatNumber(refF1, 4)} · HC Errors: ${formatInteger(sf.high_confidence_incorrect_count)}/${formatInteger(sf.high_confidence_labeled_records)} (${formatPercent(sf.high_confidence_error_rate, { decimals: 2 })})`
                : `Ref F1: ${formatNumber(refF1, 4)} · Label cov: ${formatPercent(slice.current_label_coverage_pct, { decimals: 1, isAlreadyPercentage: true })}`
            }
          />
        </div>

        {(slice.population_shift.is_new_segment ||
          slice.population_shift.is_disappeared_segment) && (
          <div className="rounded border border-[var(--status-warning)]/40 bg-[var(--status-warning-bg)] px-3 py-2 text-xs text-[var(--text-primary)]">
            {slice.population_shift.is_new_segment
              ? "Newly emerging current segment (absent or zero reference population): reference-vs-current degradation comparisons are suppressed."
              : "Disappeared segment in current batch (zero current records)."}
          </div>
        )}

        <div className="grid gap-4 md:grid-cols-2">
          <ConfidenceIntervalDisplay
            label="Current Slice Wilson Accuracy Interval"
            interval={slice.wilson_accuracy}
          />
          <ConfidenceIntervalDisplay
            label="Current Slice Wilson Error Rate Interval"
            interval={slice.wilson_error_rate}
            tone="critical"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-3 text-xs">
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3">
            <div className="text-[var(--text-muted)]">Labeled Records (Ref / Cur)</div>
            <div className="mt-1 font-mono-tech font-semibold text-[var(--text-primary)]">
              {formatInteger(slice.reference_labeled_records)} /{" "}
              {formatInteger(slice.current_labeled_records)}
            </div>
            <div className="text-[11px] text-[var(--text-secondary)]">
              Cov: {formatPercent(slice.reference_label_coverage_pct, { decimals: 1, isAlreadyPercentage: true })} /{" "}
              {formatPercent(slice.current_label_coverage_pct, { decimals: 1, isAlreadyPercentage: true })}
            </div>
          </div>

          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3">
            <div className="text-[var(--text-muted)]">Actual Positive Prevalence (Ref / Cur)</div>
            <div className="mt-1 font-mono-tech font-semibold text-[var(--text-primary)]">
              {formatPercent(slice.reference_actual_positive_rate, { decimals: 2 })} /{" "}
              {formatPercent(slice.current_actual_positive_rate, { decimals: 2 })}
            </div>
            <div className="text-[11px] text-[var(--text-secondary)]">
              Pred pos rate: {formatPercent(slice.reference_predicted_positive_rate, { decimals: 2 })} /{" "}
              {formatPercent(slice.current_predicted_positive_rate, { decimals: 2 })}
            </div>
          </div>

          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3">
            <div className="text-[var(--text-muted)]">Within-Slice Input Drift</div>
            {drift ? (
              <>
                <div className="mt-1 font-mono-tech font-semibold text-[var(--text-primary)]">
                  {formatInteger(drift.drifted_features)} /{" "}
                  {formatInteger(drift.evaluated_features)} ({drift.dataset_status})
                </div>
                <div className="text-[11px] font-mono-tech text-[var(--text-secondary)] truncate">
                  {drift.drifted_feature_names.length > 0
                    ? drift.drifted_feature_names.join(", ")
                    : "No drifted non-conditioning features"}
                </div>
              </>
            ) : (
              <div className="mt-1">
                <UnavailableMetric
                  label="Not computed"
                  reason="Within-slice drift only evaluated for bounded top slices"
                />
              </div>
            )}
          </div>
        </div>

        <ConfusionMatrix
          title={`Slice Confusion Matrix — ${slice.slice_def.name}`}
          referenceMatrix={slice.reference_confusion_matrix}
          currentMatrix={slice.current_confusion_matrix}
          testId="slice-confusion-matrix"
        />

        <EvidenceDetails
          warnings={slice.warnings}
          limitations={slice.limitations}
        />
      </div>
    </SectionCard>
  );
}

function SliceDebuggerContent({ run }: { run: MonitoringRunDetail }) {
  const { theme } = useTheme();
  const colors = getChartPalette(theme);
  const sa = run.report.slice_analysis;

  const backendCriterion =
    sa?.ranking_criterion ?? "largest_overall_accuracy_gap";
  const [criterion, setCriterion] =
    useState<SliceRankingCriterion>(backendCriterion);
  const [selectedSliceId, setSelectedSliceId] = useState<string>("");

  const { entries, source } = useMemo(() => {
    if (!sa) return { entries: [], source: "backend_ranked" as const };
    return sortSlicesByCriterion(
      sa.all_evaluations,
      criterion,
      sa.ranked_slices,
      sa.ranking_criterion,
      sa.config
    );
  }, [sa, criterion]);

  const activeEntry = useMemo(() => {
    const found = entries.find(
      (e) => e.evaluation.slice_def.slice_id === selectedSliceId
    );
    return found ?? entries[0] ?? null;
  }, [entries, selectedSliceId]);

  const topChartEntries = useMemo(
    () => entries.filter((e) => e.eligible).slice(0, 12),
    [entries]
  );

  const accComparisonTraces: PlotlyTrace[] = useMemo(() => {
    if (topChartEntries.length === 0) return [];
    const names = topChartEntries.map((e) => e.evaluation.slice_def.name);
    return [
      {
        type: "bar",
        name: "Reference Accuracy (%)",
        x: names,
        y: topChartEntries.map((e) =>
          e.evaluation.reference_performance?.accuracy != null
            ? e.evaluation.reference_performance.accuracy * 100
            : null
        ),
        marker: { color: colors.reference },
      },
      {
        type: "bar",
        name: "Current Accuracy (%)",
        x: names,
        y: topChartEntries.map((e) =>
          e.evaluation.current_performance?.accuracy != null
            ? e.evaluation.current_performance.accuracy * 100
            : null
        ),
        marker: { color: colors.currentSeries },
      },
    ];
  }, [topChartEntries, colors]);

  const divergingGapTraces: PlotlyTrace[] = useMemo(() => {
    const withGap = topChartEntries.filter(
      (e) => e.evaluation.overall_accuracy_gap != null
    );
    if (withGap.length === 0) return [];
    const vals = withGap.map(
      (e) => (e.evaluation.overall_accuracy_gap ?? 0) * 100
    );
    return [
      {
        type: "bar",
        name: "Gap vs Overall (pp)",
        x: withGap.map((e) => e.evaluation.slice_def.name),
        y: vals,
        marker: {
          color: vals.map((v) =>
            v < -5 ? colors.critical : v < 0 ? colors.warning : colors.healthy
          ),
        },
        hovertemplate: "%{x}<br>Overall Gap: %{y:.2f} pp<extra></extra>",
      },
    ];
  }, [topChartEntries, colors]);

  const shareTraces: PlotlyTrace[] = useMemo(() => {
    const topPop = entries.slice(0, 12);
    if (topPop.length === 0) return [];
    const names = topPop.map((e) => e.evaluation.slice_def.name);
    return [
      {
        type: "bar",
        name: "Reference Share (%)",
        x: names,
        y: topPop.map(
          (e) => e.evaluation.population_shift.reference_share * 100
        ),
        marker: { color: colors.reference },
      },
      {
        type: "bar",
        name: "Current Share (%)",
        x: names,
        y: topPop.map(
          (e) => e.evaluation.population_shift.current_share * 100
        ),
        marker: { color: colors.warning },
      },
    ];
  }, [entries, colors]);

  const columns: DataTableColumn<SortedSliceEntry>[] = [
    {
      key: "rank",
      header: "Rank",
      align: "right",
      render: (item) => (
        <span className="font-mono-tech font-semibold text-[var(--text-primary)]">
          {item.rank !== null ? `#${item.rank}` : "—"}
        </span>
      ),
    },
    {
      key: "slice_name",
      header: "Slice",
      render: (item) => {
        const ev = item.evaluation;
        const isSelected =
          activeEntry?.evaluation.slice_def.slice_id === ev.slice_def.slice_id;
        return (
          <button
            type="button"
            onClick={() => setSelectedSliceId(ev.slice_def.slice_id)}
            className={cn(
              "font-mono-tech text-left font-medium hover:underline cursor-pointer",
              isSelected
                ? "text-[var(--accent-primary)] underline"
                : "text-[var(--text-primary)]"
            )}
          >
            {ev.slice_def.name}
          </button>
        );
      },
    },
    {
      key: "support",
      header: "Support Status",
      render: (item) => (
        <SupportIndicator
          status={item.evaluation.support_status}
          sampleCount={item.evaluation.current_total_records}
          label="n"
        />
      ),
    },
    {
      key: "cur_acc",
      header: "Cur Accuracy",
      align: "right",
      render: (item) =>
        item.evaluation.current_performance?.accuracy != null
          ? formatPercent(item.evaluation.current_performance.accuracy, {
              decimals: 2,
            })
          : "Unavailable",
    },
    {
      key: "overall_gap",
      header: "Overall Gap",
      align: "right",
      render: (item) =>
        item.evaluation.overall_accuracy_gap != null ? (
          <MetricDelta
            value={item.evaluation.overall_accuracy_gap * 100}
            unit="pp"
            higherIsBetter
          />
        ) : (
          <UnavailableMetric />
        ),
    },
    {
      key: "comp_gap",
      header: "Comp Gap",
      align: "right",
      render: (item) =>
        item.evaluation.complement_accuracy_gap != null ? (
          <MetricDelta
            value={item.evaluation.complement_accuracy_gap * 100}
            unit="pp"
            higherIsBetter
          />
        ) : (
          <UnavailableMetric />
        ),
    },
    {
      key: "error_contrib",
      header: "Error Contrib",
      align: "right",
      render: (item) =>
        item.evaluation.error_contribution_share != null
          ? formatPercent(item.evaluation.error_contribution_share, {
              decimals: 2,
            })
          : "Unavailable",
    },
    {
      key: "reason",
      header: "Eligibility / Evidence",
      render: (item) => (
        <span className="text-xs text-[var(--text-secondary)]">
          {item.reason}
        </span>
      ),
    },
  ];

  const sliceTableAlt = (
    <table className="w-full border-collapse text-xs">
      <thead>
        <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
          <th scope="col" className="py-1.5 px-2 text-left">Slice</th>
          <th scope="col" className="py-1.5 px-2 text-right">Ref Acc</th>
          <th scope="col" className="py-1.5 px-2 text-right">Cur Acc</th>
          <th scope="col" className="py-1.5 px-2 text-right">Overall Gap</th>
          <th scope="col" className="py-1.5 px-2 text-right">Cur Share</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-[var(--border-subtle)] font-mono-tech">
        {topChartEntries.map((item) => {
          const ev = item.evaluation;
          return (
            <tr key={ev.slice_def.slice_id}>
              <td className="py-1.5 px-2 text-left">{ev.slice_def.name}</td>
              <td className="py-1.5 px-2 text-right">
                {formatPercent(ev.reference_performance?.accuracy, { decimals: 2 })}
              </td>
              <td className="py-1.5 px-2 text-right">
                {formatPercent(ev.current_performance?.accuracy, { decimals: 2 })}
              </td>
              <td className="py-1.5 px-2 text-right">
                {ev.overall_accuracy_gap != null
                  ? formatPercentagePoints(ev.overall_accuracy_gap * 100, { decimals: 2 })
                  : "Unavailable"}
              </td>
              <td className="py-1.5 px-2 text-right">
                {formatPercent(ev.population_shift.current_share, { decimals: 2 })}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );

  if (!sa) {
    return (
      <NoDataChartState
        title="Slice Analysis Unavailable"
        reason="Slice discovery and debugging did not produce results for this monitoring run."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div
        role="note"
        className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/40 p-3.5 space-y-1.5 text-xs text-[var(--text-secondary)]"
      >
        <div className="flex items-center gap-2 font-semibold text-[var(--text-primary)]">
          <ShieldAlert
            className="h-4 w-4 text-[var(--accent-primary)] shrink-0"
            aria-hidden="true"
          />
          <span>Slice Debugging Scope & Statistical Limitations</span>
          <MetricDefinitionTooltip metricKey="wilson_ci" label="Wilson CI" />
        </div>
        <ul className="list-disc pl-5 space-y-0.5 text-[11px]">
          <li>
            <strong>Non-additive error shares:</strong> Overlapping feature slices share records; never sum error contribution percentages across slices.
          </li>
          <li>
            <strong>Exploratory associations only:</strong> Worst-performing slice ranking highlights subgroup weakness and does not prove causal root cause or establish fairness certification.
          </li>
          <li>
            <strong>Support, bias & multiplicity:</strong> Partial labeling may introduce selection bias, minimum support gates prevent tiny-slice noise ranking, and evaluating many slices increases multiple-comparison sensitivity.
          </li>
        </ul>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Evaluated / Discovered"
          value={`${formatInteger(sa.evaluated_slices_count)} / ${formatInteger(sa.total_discovered_slices ?? sa.evaluated_slices_count)}`}
          subtext={`Skipped during discovery: ${formatInteger(sa.skipped_slices.length)}`}
        />
        <MetricCard
          label="Supported Slices"
          value={formatInteger(sa.supported_slices_count)}
          subtext="Met minimum record and per-class support thresholds."
        />
        <MetricCard
          label="Insufficient Support"
          value={formatInteger(sa.insufficient_support_count)}
          subtext="Excluded from confirmed severe rankings."
        />
        <MetricCard
          label="Active Ranking Source"
          value={source === "backend_ranked" ? "Backend Authoritative" : "Client Re-sorted"}
          subtext={SLICE_CRITERIA_META[criterion].label}
        />
      </div>

      {/* Ranking Control & Ranked Slice Table */}
      <SectionCard
        title="Ranked Slice Explorer"
        description={
          source === "backend_ranked"
            ? `Showing authoritative backend ranking for '${criterion}'.`
            : `Sorted client-side across ${formatInteger(sa.all_evaluations.length)} exported slice evaluations using '${criterion}' (preserving metric eligibility).`
        }
        actions={
          <label className="inline-flex items-center gap-2 text-xs text-[var(--text-secondary)]">
            <span>Ranking Criterion</span>
            <select
              aria-label="Slice ranking criterion"
              value={criterion}
              onChange={(e) =>
                setCriterion(e.target.value as SliceRankingCriterion)
              }
              className="h-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 text-xs text-[var(--text-primary)] font-mono-tech"
            >
              {(
                Object.keys(SLICE_CRITERIA_META) as SliceRankingCriterion[]
              ).map((key) => (
                <option key={key} value={key}>
                  {SLICE_CRITERIA_META[key].label}
                </option>
              ))}
            </select>
          </label>
        }
      >
        <FilterableDataTable
          rows={entries}
          columns={columns}
          rowKey={(item) => item.evaluation.slice_def.slice_id}
          searchPlaceholder="Search slice name or feature..."
          matchesSearch={(item, q) =>
            item.evaluation.slice_def.name.toLowerCase().includes(q) ||
            item.evaluation.slice_def.feature_names.some((f) =>
              f.toLowerCase().includes(q)
            )
          }
          filterLabel="Support"
          filterOptions={[
            { label: "Supported only", value: "supported" },
            { label: "Insufficient / Ineligible", value: "unsupported" },
          ]}
          matchesFilter={(item, val) => {
            const ok =
              SLICE_SUPPORT_LABELS[item.evaluation.support_status].isSupported;
            return val === "supported" ? ok : !ok;
          }}
        />
      </SectionCard>

      {activeEntry ? (
        <SelectedSliceDetail slice={activeEntry.evaluation} />
      ) : null}

      {/* Scientific Slice Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <ScientificChart
          title="Reference vs. Current Slice Accuracy (%)"
          subtitle="Top eligible slices under active criterion."
          traces={accComparisonTraces}
          height={290}
          isEmpty={accComparisonTraces.length === 0}
          emptyMessage="Accuracy metrics are unavailable (missing ground-truth labels or insufficient support)."
          layout={{
            barmode: "group",
            yaxis: { title: { text: "Accuracy (%)" }, range: [0, 105] },
            margin: { b: 90 },
          }}
          tabularAlternative={sliceTableAlt}
        />

        <ScientificChart
          title="Diverging Overall Accuracy Gap (pp)"
          subtitle="Negative bars indicate slices underperforming the current batch overall accuracy."
          traces={divergingGapTraces}
          height={290}
          isEmpty={divergingGapTraces.length === 0}
          emptyMessage="Overall accuracy gaps unavailable for current batch."
          layout={{
            yaxis: { title: { text: "Accuracy Gap (pp)" }, zeroline: true },
            margin: { b: 90 },
          }}
          tabularAlternative={sliceTableAlt}
        />
      </div>

      <ScientificChart
        title="Slice Population Composition Shift (Reference vs. Current Share %)"
        subtitle="Larger population share does not automatically imply worse model performance."
        traces={shareTraces}
        height={270}
        isEmpty={shareTraces.length === 0}
        emptyMessage="No evaluated slice share information available."
        layout={{
          barmode: "group",
          yaxis: { title: { text: "Batch Share (%)" } },
          margin: { b: 90 },
        }}
        tabularAlternative={sliceTableAlt}
      />

      {sa.skipped_slices.length > 0 ||
      sa.warnings.length > 0 ||
      sa.limitations.length > 0 ? (
        <SectionCard title="Discovery Diagnostics & Limitations">
          <div className="space-y-4">
            {sa.skipped_slices.length > 0 ? (
              <div className="text-xs space-y-1">
                <div className="font-semibold text-[var(--text-secondary)] flex items-center gap-1.5">
                  <Info className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    Skipped Slice Features ({sa.skipped_slices.length})
                  </span>
                </div>
                <ul className="list-disc pl-5 text-[var(--text-secondary)]">
                  {sa.skipped_slices.map((sk, idx) => (
                    <li key={idx}>
                      <span className="font-mono-tech">{sk.feature_name}</span>:{" "}
                      {sk.reason}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            <EvidenceDetails
              warnings={sa.warnings}
              limitations={sa.limitations}
            />
          </div>
        </SectionCard>
      ) : null}

      <AnalyticalAvailabilityPanel
        availability={run.report.analytical_availability}
        filterKeys={["slice_analysis"]}
      />
    </div>
  );
}

export function SliceDebuggerView({ runId }: { runId: string }) {
  return (
    <RunWorkspaceShell
      runId={runId}
      pageTitle="Slice Debugger"
      pageDescription="Inspect worst-performing population segments, complement gaps, Wilson confidence intervals, and support gates."
    >
      {(run) => <SliceDebuggerContent run={run} />}
    </RunWorkspaceShell>
  );
}
