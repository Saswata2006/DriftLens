"use client";

import React, { useMemo } from "react";
import type { PlotlyTrace } from "plotly.js-dist-min";
import { ScientificChart } from "@/components/charts/ScientificChart";
import { getChartPalette } from "@/lib/charts/theme";
import { formatInteger, formatNumber, formatPercent } from "@/lib/formatters/metrics";
import type { OutputDistributionSummary } from "@/lib/schemas/api";
import { useTheme } from "@/providers/ThemeProvider";

export function DistributionComparison({
  title,
  subtitle,
  referenceSummary,
  currentSummary,
  footerNote,
}: {
  title: string;
  subtitle?: string;
  referenceSummary?: OutputDistributionSummary | null;
  currentSummary?: OutputDistributionSummary | null;
  footerNote?: string;
}) {
  const { theme } = useTheme();
  const colors = getChartPalette(theme);

  const quantileMetrics = useMemo(() => {
    if (!referenceSummary || !currentSummary) return [];
    const points: Array<{
      label: string;
      refVal: number | null | undefined;
      curVal: number | null | undefined;
    }> = [
      { label: "Min", refVal: referenceSummary.min, curVal: currentSummary.min },
      { label: "Q10", refVal: referenceSummary.q10, curVal: currentSummary.q10 },
      { label: "Q25", refVal: referenceSummary.q25, curVal: currentSummary.q25 },
      { label: "Median", refVal: referenceSummary.median, curVal: currentSummary.median },
      { label: "Mean", refVal: referenceSummary.mean, curVal: currentSummary.mean },
      { label: "Q75", refVal: referenceSummary.q75, curVal: currentSummary.q75 },
      { label: "Q90", refVal: referenceSummary.q90, curVal: currentSummary.q90 },
      { label: "Max", refVal: referenceSummary.max, curVal: currentSummary.max },
    ];
    return points.filter((p) => p.refVal != null || p.curVal != null);
  }, [referenceSummary, currentSummary]);

  const traces: PlotlyTrace[] = useMemo(() => {
    if (quantileMetrics.length === 0) return [];
    return [
      {
        type: "scatter",
        mode: "lines+markers",
        name: "Reference",
        x: quantileMetrics.map((p) => p.label),
        y: quantileMetrics.map((p) => p.refVal ?? null),
        line: { color: colors.reference, width: 2, dash: "dash" },
        marker: { color: colors.reference, size: 6 },
      },
      {
        type: "scatter",
        mode: "lines+markers",
        name: "Current",
        x: quantileMetrics.map((p) => p.label),
        y: quantileMetrics.map((p) => p.curVal ?? null),
        line: { color: colors.currentSeries, width: 2.5 },
        marker: { color: colors.currentSeries, size: 7 },
      },
    ];
  }, [quantileMetrics, colors]);

  const tableAlt = (
    <table className="w-full border-collapse text-xs">
      <thead>
        <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
          <th scope="col" className="py-1.5 px-2 text-left">Statistic</th>
          <th scope="col" className="py-1.5 px-2 text-right">Reference</th>
          <th scope="col" className="py-1.5 px-2 text-right">Current</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-[var(--border-subtle)] font-mono-tech">
        {quantileMetrics.map((p) => (
          <tr key={p.label}>
            <td className="py-1.5 px-2 text-left font-sans text-[var(--text-primary)]">{p.label}</td>
            <td className="py-1.5 px-2 text-right">{formatNumber(p.refVal, 4)}</td>
            <td className="py-1.5 px-2 text-right">{formatNumber(p.curVal, 4)}</td>
          </tr>
        ))}
        {referenceSummary && currentSummary ? (
          <>
            <tr>
              <td className="py-1.5 px-2 text-left font-sans">High-Confidence Freq</td>
              <td className="py-1.5 px-2 text-right">
                {formatPercent(referenceSummary.high_confidence_frequency, { decimals: 2 })}
              </td>
              <td className="py-1.5 px-2 text-right">
                {formatPercent(currentSummary.high_confidence_frequency, { decimals: 2 })}
              </td>
            </tr>
            <tr>
              <td className="py-1.5 px-2 text-left font-sans">Low-Confidence Freq</td>
              <td className="py-1.5 px-2 text-right">
                {formatPercent(referenceSummary.low_confidence_frequency, { decimals: 2 })}
              </td>
              <td className="py-1.5 px-2 text-right">
                {formatPercent(currentSummary.low_confidence_frequency, { decimals: 2 })}
              </td>
            </tr>
            <tr>
              <td className="py-1.5 px-2 text-left font-sans">Valid / Missing Count</td>
              <td className="py-1.5 px-2 text-right">
                {formatInteger(referenceSummary.count)} / {formatInteger(referenceSummary.missing_count)}
              </td>
              <td className="py-1.5 px-2 text-right">
                {formatInteger(currentSummary.count)} / {formatInteger(currentSummary.missing_count)}
              </td>
            </tr>
          </>
        ) : null}
      </tbody>
    </table>
  );

  return (
    <ScientificChart
      title={title}
      subtitle={subtitle}
      traces={traces}
      height={260}
      isEmpty={!referenceSummary || !currentSummary || quantileMetrics.length === 0}
      emptyMessage="Output distribution quantile summaries are unavailable for the current monitoring mode."
      layout={{
        yaxis: { title: { text: "Value [0, 1]" }, range: [0, 1.02] },
      }}
      tabularAlternative={tableAlt}
      footerNote={footerNote}
    />
  );
}
