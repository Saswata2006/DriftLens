import React from "react";
import { UnavailableMetric } from "@/components/shared/UnavailableMetric";
import { formatInteger, formatPercent } from "@/lib/formatters/metrics";
import type { WilsonInterval } from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";

export function ConfidenceIntervalDisplay({
  label,
  interval,
  tone = "neutral",
  className,
}: {
  label: string;
  interval: WilsonInterval | null | undefined;
  tone?: "neutral" | "critical";
  className?: string;
}) {
  if (!interval) {
    return (
      <div
        className={cn(
          "rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3",
          className
        )}
      >
        <div className="text-[11px] font-medium text-[var(--text-secondary)]">
          {label}
        </div>
        <div className="mt-1">
          <UnavailableMetric reason="Insufficient labeled observations for interval estimation" />
        </div>
      </div>
    );
  }

  const lowerPct = Math.max(0, Math.min(100, interval.lower * 100));
  const upperPct = Math.max(0, Math.min(100, interval.upper * 100));
  const estPct = Math.max(0, Math.min(100, interval.estimate * 100));
  const barColor =
    tone === "critical" ? "var(--status-critical)" : "var(--accent-primary)";

  return (
    <div
      className={cn(
        "rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3 space-y-2",
        className
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-medium text-[var(--text-secondary)]">{label}</span>
        <span className="font-mono-tech text-[11px] text-[var(--text-muted)]">
          {formatPercent(interval.confidence_level, { decimals: 0 })} Wilson CI · n=
          {formatInteger(interval.n)}
        </span>
      </div>

      <div className="flex items-baseline justify-between gap-2 font-mono-tech">
        <span className="text-sm font-semibold text-[var(--text-primary)]">
          {formatPercent(interval.estimate, { decimals: 2 })}
        </span>
        <span className="text-xs text-[var(--text-secondary)]">
          [{formatPercent(interval.lower, { decimals: 2 })},{" "}
          {formatPercent(interval.upper, { decimals: 2 })}]
        </span>
      </div>

      {/* Visual proportional bar spanning 0% to 100% */}
      <div
        aria-hidden="true"
        className="relative h-2 w-full rounded-full bg-[var(--bg-elevated)] overflow-hidden"
      >
        <div
          style={{
            left: `${lowerPct}%`,
            width: `${Math.max(1.5, upperPct - lowerPct)}%`,
            backgroundColor: barColor,
            opacity: 0.35,
          }}
          className="absolute top-0 bottom-0 rounded-full"
        />
        <div
          style={{
            left: `calc(${estPct}% - 2px)`,
            backgroundColor: barColor,
          }}
          className="absolute top-0 bottom-0 w-1 rounded-full"
        />
      </div>
    </div>
  );
}
