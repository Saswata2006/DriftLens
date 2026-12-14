import React from "react";
import { AlertCircle, CheckCircle2, ShieldAlert } from "lucide-react";

export function AnalyticalAvailabilityPanel({
  availability,
  filterKeys,
  title = "Analytical Availability",
}: {
  availability: Record<string, string>;
  filterKeys?: string[];
  title?: string;
}) {
  const entries = Object.entries(availability).filter(
    ([key]) => !filterKeys || filterKeys.includes(key)
  );
  if (entries.length === 0) return null;

  return (
    <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 space-y-2.5">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
        {title}
      </h3>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {entries.map(([key, status]) => {
          const isOk = status === "available";
          const isBlocked = status === "blocked_by_quality" || status === "invalid_input";
          const colorVar = isOk
            ? "var(--status-healthy)"
            : isBlocked
              ? "var(--status-critical)"
              : "var(--status-unavailable)";

          return (
            <div
              key={key}
              className="flex items-center justify-between gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-1.5 text-xs"
            >
              <span className="font-mono-tech text-[var(--text-secondary)] truncate">
                {key}
              </span>
              <span
                style={{ color: colorVar }}
                className="font-mono-tech font-medium inline-flex items-center gap-1 shrink-0"
              >
                {isOk ? (
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                ) : isBlocked ? (
                  <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                ) : (
                  <AlertCircle className="h-3 w-3" aria-hidden="true" />
                )}
                {status}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
