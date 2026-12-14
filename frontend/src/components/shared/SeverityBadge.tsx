import React from "react";
import type { AlertSeverity } from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";

const SEVERITY_META: Record<
  AlertSeverity,
  { label: string; colorVar: string; bgVar: string }
> = {
  info: {
    label: "Info",
    colorVar: "var(--status-info)",
    bgVar: "var(--status-info-bg)",
  },
  warning: {
    label: "Warning",
    colorVar: "var(--status-warning)",
    bgVar: "var(--status-warning-bg)",
  },
  high: {
    label: "High",
    colorVar: "var(--status-high)",
    bgVar: "var(--status-high-bg)",
  },
  critical: {
    label: "Critical",
    colorVar: "var(--status-critical)",
    bgVar: "var(--status-critical-bg)",
  },
};

export function SeverityBadge({
  severity,
  className,
}: {
  severity: AlertSeverity;
  className?: string;
}) {
  const meta = SEVERITY_META[severity];
  return (
    <span
      data-severity={severity}
      style={{ color: meta.colorVar, backgroundColor: meta.bgVar }}
      className={cn(
        "inline-flex items-center rounded px-2 py-0.5 text-xs font-medium border border-current/20 whitespace-nowrap",
        className
      )}
    >
      {meta.label}
    </span>
  );
}
