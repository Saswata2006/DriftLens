import React from "react";
import type { OverallMonitoringStatus } from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";

const STATUS_META: Record<
  OverallMonitoringStatus,
  { label: string; colorVar: string; bgVar: string }
> = {
  healthy: {
    label: "Healthy",
    colorVar: "var(--status-healthy)",
    bgVar: "var(--status-healthy-bg)",
  },
  warning: {
    label: "Warning",
    colorVar: "var(--status-warning)",
    bgVar: "var(--status-warning-bg)",
  },
  action_required: {
    label: "Action Required",
    colorVar: "var(--status-high)",
    bgVar: "var(--status-high-bg)",
  },
  critical: {
    label: "Critical",
    colorVar: "var(--status-critical)",
    bgVar: "var(--status-critical-bg)",
  },
  limited_visibility: {
    label: "Limited Visibility",
    colorVar: "var(--status-unavailable)",
    bgVar: "var(--status-unavailable-bg)",
  },
  insufficient_data: {
    label: "Insufficient Data",
    colorVar: "var(--status-unavailable)",
    bgVar: "var(--status-unavailable-bg)",
  },
  invalid_input: {
    label: "Invalid Input",
    colorVar: "var(--status-critical)",
    bgVar: "var(--status-critical-bg)",
  },
};

export function getStatusLabel(status: OverallMonitoringStatus): string {
  return STATUS_META[status].label;
}

export function StatusBadge({
  status,
  className,
}: {
  status: OverallMonitoringStatus;
  className?: string;
}) {
  const meta = STATUS_META[status];
  return (
    <span
      data-status={status}
      style={{ color: meta.colorVar, backgroundColor: meta.bgVar }}
      className={cn(
        "inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-xs font-medium border border-current/20 whitespace-nowrap",
        className
      )}
    >
      <span
        aria-hidden="true"
        className="h-1.5 w-1.5 rounded-full bg-current"
      />
      {meta.label}
    </span>
  );
}
