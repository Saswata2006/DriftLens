import React from "react";
import { formatDelta, formatPercentagePoints } from "@/lib/formatters/metrics";
import { UnavailableMetric } from "@/components/shared/UnavailableMetric";
import { cn } from "@/lib/utils/cn";

export function MetricDelta({
  value,
  unit = "decimal",
  higherIsBetter = true,
  className,
}: {
  value: number | null | undefined;
  unit?: "decimal" | "pp";
  higherIsBetter?: boolean;
  className?: string;
}) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return <UnavailableMetric className={className} />;
  }

  const formatted =
    unit === "pp" ? formatPercentagePoints(value) : formatDelta(value);

  const isNeutral = Math.abs(value) < 1e-9;
  const isPositiveOutcome = higherIsBetter ? value > 0 : value < 0;

  const colorStyle = isNeutral
    ? "var(--text-secondary)"
    : isPositiveOutcome
      ? "var(--status-healthy)"
      : "var(--status-critical)";

  return (
    <span
      style={{ color: colorStyle }}
      className={cn("font-mono-tech text-xs font-medium", className)}
    >
      {formatted}
    </span>
  );
}
