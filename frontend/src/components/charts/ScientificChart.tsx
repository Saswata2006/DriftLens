"use client";

import React, { useEffect, useRef, useState } from "react";
import type { PlotlyConfig, PlotlyLayout, PlotlyTrace } from "plotly.js-dist-min";
import { Table2 } from "lucide-react";
import { ChartContainer } from "@/components/shared/ChartContainer";
import { NoDataChartState } from "@/components/charts/NoDataChartState";
import { BASE_PLOTLY_CONFIG, getPlotlyThemeLayout } from "@/lib/charts/theme";
import { useTheme } from "@/providers/ThemeProvider";

export function ScientificChart({
  title,
  subtitle,
  traces,
  layout,
  config,
  height = 300,
  isEmpty = false,
  emptyTitle,
  emptyMessage,
  tabularAlternative,
  footerNote,
  testId,
}: {
  title: string;
  subtitle?: string;
  traces: PlotlyTrace[];
  layout?: Partial<PlotlyLayout>;
  config?: Partial<PlotlyConfig>;
  height?: number;
  isEmpty?: boolean;
  emptyTitle?: string;
  emptyMessage?: string;
  tabularAlternative?: React.ReactNode;
  footerNote?: string;
  testId?: string;
}) {
  const { theme } = useTheme();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [showTable, setShowTable] = useState(false);
  const [renderFailed, setRenderFailed] = useState(false);

  useEffect(() => {
    if (isEmpty || traces.length === 0 || showTable) return;
    const node = containerRef.current;
    if (!node) return;

    let cancelled = false;
    let observer: ResizeObserver | null = null;
    let plotlyRef: typeof import("plotly.js-dist-min").default | null = null;

    async function mountChart() {
      try {
        const plotlyModule = await import("plotly.js-dist-min");
        if (cancelled || !node) return;
        const Plotly = plotlyModule.default;
        plotlyRef = Plotly;

        const mergedLayout = getPlotlyThemeLayout(theme, {
          height,
          ...layout,
        });
        const mergedConfig: PlotlyConfig = {
          ...BASE_PLOTLY_CONFIG,
          ...config,
        };

        await Plotly.react(node, traces, mergedLayout, mergedConfig);
        if (cancelled || !node) return;

        if (typeof ResizeObserver !== "undefined") {
          observer = new ResizeObserver(() => {
            if (
              !cancelled &&
              node &&
              node.isConnected &&
              node.offsetParent !== null &&
              node.clientWidth > 0 &&
              node.clientHeight > 0
            ) {
              try {
                Plotly.Plots.resize(node);
              } catch {
                // Ignore transient resize errors during unmount
              }
            }
          });
          observer.observe(node);
        }
      } catch {
        if (!cancelled) {
          setRenderFailed(true);
        }
      }
    }

    void mountChart();

    return () => {
      cancelled = true;
      observer?.disconnect();
      if (plotlyRef && node) {
        try {
          plotlyRef.purge(node);
        } catch {
          // Ignore purge failures during teardown
        }
      }
    };
  }, [traces, layout, config, theme, height, isEmpty, showTable]);

  if (isEmpty || traces.length === 0) {
    return (
      <ChartContainer title={title} subtitle={subtitle}>
        <NoDataChartState
          title={emptyTitle ?? "No visualization data available"}
          reason={
            emptyMessage ??
            "Insufficient observations or missing inputs prevent rendering this chart."
          }
        />
      </ChartContainer>
    );
  }

  return (
    <ChartContainer title={title} subtitle={subtitle}>
      <div data-testid={testId ?? "scientific-chart"} className="space-y-3">
        {tabularAlternative ? (
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setShowTable((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
            >
              <Table2 className="h-3.5 w-3.5" aria-hidden="true" />
              {showTable ? "Show Chart" : "Show Accessible Table"}
            </button>
          </div>
        ) : null}

        {showTable && tabularAlternative ? (
          <div
            tabIndex={0}
            role="region"
            aria-label={`${title} accessible data table`}
            className="overflow-x-auto"
          >
            {tabularAlternative}
          </div>
        ) : renderFailed && tabularAlternative ? (
          <div className="space-y-2">
            <p className="text-xs text-[var(--text-muted)]">
              Interactive chart fallback table:
            </p>
            {tabularAlternative}
          </div>
        ) : (
          <div
            ref={containerRef}
            style={{ minHeight: `${height}px` }}
            className="w-full"
            aria-label={title}
          />
        )}

        {footerNote ? (
          <p className="text-[11px] text-[var(--text-muted)] leading-relaxed border-t border-[var(--border-subtle)] pt-2">
            {footerNote}
          </p>
        ) : null}
      </div>
    </ChartContainer>
  );
}
