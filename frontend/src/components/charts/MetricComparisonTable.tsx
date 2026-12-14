"use client";

import React from "react";
import { DataTable, type DataTableColumn } from "@/components/shared/DataTable";
import { MetricDelta } from "@/components/shared/MetricDelta";
import { UnavailableMetric } from "@/components/shared/UnavailableMetric";
import {
  formatDelta,
  formatNumber,
  formatPercent,
  formatPercentagePoints,
} from "@/lib/formatters/metrics";
import type { MetricComparison } from "@/lib/schemas/api";

const RATE_METRICS = new Set([
  "accuracy",
  "balanced_accuracy",
  "precision",
  "recall",
  "specificity",
]);

export function MetricComparisonTable({
  comparisons,
}: {
  comparisons: MetricComparison[];
}) {
  const columns: DataTableColumn<MetricComparison>[] = [
    {
      key: "metric_name",
      header: "Metric",
      render: (row) => (
        <span className="font-medium capitalize text-[var(--text-primary)]">
          {row.metric_name.replace(/_/g, " ")}
        </span>
      ),
    },
    {
      key: "reference_value",
      header: "Reference",
      align: "right",
      render: (row) => (
        <span className="font-mono-tech">
          {row.reference_value !== null && row.reference_value !== undefined
            ? RATE_METRICS.has(row.metric_name)
              ? formatPercent(row.reference_value, { decimals: 2 })
              : formatNumber(row.reference_value, 4)
            : "Unavailable"}
        </span>
      ),
    },
    {
      key: "current_value",
      header: "Current",
      align: "right",
      render: (row) => (
        <span className="font-mono-tech">
          {row.current_value !== null && row.current_value !== undefined
            ? RATE_METRICS.has(row.metric_name)
              ? formatPercent(row.current_value, { decimals: 2 })
              : formatNumber(row.current_value, 4)
            : "Unavailable"}
        </span>
      ),
    },
    {
      key: "absolute_change",
      header: "Absolute Change",
      align: "right",
      render: (row) => {
        if (row.absolute_change === null || row.absolute_change === undefined) {
          return <UnavailableMetric />;
        }
        const higherIsBetter = row.expected_direction === "higher_is_better";
        if (RATE_METRICS.has(row.metric_name)) {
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
      key: "relative_change",
      header: "Relative Change",
      align: "right",
      render: (row) =>
        row.relative_change !== null && row.relative_change !== undefined ? (
          <span className="font-mono-tech text-[var(--text-secondary)]">
            {row.relative_change >= 0 ? "+" : ""}
            {formatPercent(row.relative_change, { decimals: 1 })}
          </span>
        ) : (
          <UnavailableMetric label="N/A" reason="Undefined relative change when reference metric is near zero" />
        ),
    },
    {
      key: "expected_direction",
      header: "Direction",
      render: (row) => (
        <span className="text-[11px] font-mono-tech text-[var(--text-secondary)]">
          {row.expected_direction === "higher_is_better" ? "Higher ↑" : "Lower ↓"}
        </span>
      ),
    },
    {
      key: "tolerance",
      header: "Tolerance",
      align: "right",
      render: (row) => (
        <span className="font-mono-tech text-[var(--text-secondary)]">
          {RATE_METRICS.has(row.metric_name)
            ? formatPercentagePoints(row.tolerance * 100, {
                decimals: 1,
                signed: false,
              })
            : formatNumber(row.tolerance, 3)}
        </span>
      ),
    },
    {
      key: "degradation_status",
      header: "Status",
      render: (row) => {
        const color =
          row.degradation_status === "degraded"
            ? "var(--status-critical)"
            : row.degradation_status === "improved"
              ? "var(--status-healthy)"
              : row.degradation_status === "stable"
                ? "var(--text-secondary)"
                : "var(--status-unavailable)";
        return (
          <span
            style={{ color }}
            className="text-xs font-mono-tech uppercase font-medium"
          >
            {row.degradation_status}
          </span>
        );
      },
    },
  ];

  return (
    <DataTable
      columns={columns}
      rows={comparisons}
      rowKey={(r) => r.metric_name}
      emptyMessage="No metric comparisons available."
    />
  );
}
