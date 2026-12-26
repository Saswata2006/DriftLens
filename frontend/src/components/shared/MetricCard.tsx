import React from "react";
import { UnavailableMetric } from "@/components/shared/UnavailableMetric";
import { cn } from "@/lib/utils/cn";

export function MetricCard({
  label,
  value,
  subtext,
  delta,
  unavailableReason,
  unavailableLabel,
  className,
}: {
  label: string;
  value: string | null | undefined;
  subtext?: string;
  delta?: React.ReactNode;
  unavailableReason?: string;
  unavailableLabel?: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 flex flex-col justify-between gap-2",
        className
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-[var(--text-secondary)]">
          {label}
        </span>
        {delta}
      </div>
      <div>
        {value !== null && value !== undefined && value !== "Unavailable" ? (
          <div className="text-2xl font-semibold font-mono-tech text-[var(--text-primary)] tracking-tight">
            {value}
          </div>
        ) : (
          <UnavailableMetric label={unavailableLabel} reason={unavailableReason} className="text-sm py-1" />
        )}
      </div>
      {subtext ? (
        <p className="text-xs text-[var(--text-secondary)] leading-relaxed">{subtext}</p>
      ) : null}
    </div>
  );
}
