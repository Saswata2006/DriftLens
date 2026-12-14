import React from "react";
import { SLICE_SUPPORT_LABELS } from "@/lib/analytics/helpers";
import type { SliceSupportStatus } from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";

export function SupportIndicator({
  status,
  sampleCount,
  label = "Support",
  className,
}: {
  status: SliceSupportStatus;
  sampleCount?: number;
  label?: string;
  className?: string;
}) {
  const meta = SLICE_SUPPORT_LABELS[status];
  const colorVar =
    meta.tone === "healthy"
      ? "var(--status-healthy)"
      : meta.tone === "warning"
        ? "var(--status-warning)"
        : meta.tone === "critical"
          ? "var(--status-critical)"
          : "var(--status-unavailable)";
  const bgVar =
    meta.tone === "healthy"
      ? "var(--status-healthy-bg)"
      : meta.tone === "warning"
        ? "var(--status-warning-bg)"
        : meta.tone === "critical"
          ? "var(--status-critical-bg)"
          : "var(--status-unavailable-bg)";

  return (
    <span
      data-support-status={status}
      style={{ color: colorVar, backgroundColor: bgVar }}
      className={cn(
        "inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-[11px] font-medium border border-current/20 whitespace-nowrap",
        className
      )}
    >
      <span>{meta.label}</span>
      {sampleCount !== undefined ? (
        <span className="font-mono-tech opacity-85">
          ({label}: {sampleCount.toLocaleString("en-US")})
        </span>
      ) : null}
    </span>
  );
}
