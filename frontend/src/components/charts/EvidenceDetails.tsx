import React from "react";
import { AlertTriangle, CheckCircle2, Info } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export function EvidenceDetails({
  reasons = [],
  warnings = [],
  limitations = [],
  className,
}: {
  reasons?: string[];
  warnings?: string[];
  limitations?: string[];
  className?: string;
}) {
  if (reasons.length === 0 && warnings.length === 0 && limitations.length === 0) {
    return null;
  }

  return (
    <div className={cn("space-y-3 text-xs", className)}>
      {reasons.length > 0 ? (
        <div className="space-y-1.5">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
            Decision Evidence
          </h4>
          <ul className="space-y-1">
            {reasons.map((reason, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-2 text-[var(--text-primary)]"
              >
                <CheckCircle2
                  className="h-3.5 w-3.5 shrink-0 text-[var(--accent-primary)] mt-0.5"
                  aria-hidden="true"
                />
                <span>{reason}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {warnings.length > 0 ? (
        <div className="space-y-1.5">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--status-warning)]">
            Warnings
          </h4>
          <ul className="space-y-1">
            {warnings.map((warning, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 rounded border border-[var(--status-warning)]/40 bg-[var(--status-warning-bg)] p-2 text-[var(--text-primary)]"
              >
                <AlertTriangle
                  className="h-3.5 w-3.5 shrink-0 text-[var(--status-warning)] mt-0.5"
                  aria-hidden="true"
                />
                <span>{warning}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {limitations.length > 0 ? (
        <div className="space-y-1.5">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
            Methodological Limitations
          </h4>
          <ul className="space-y-1">
            {limitations.map((lim, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/40 p-2 text-[var(--text-secondary)]"
              >
                <Info
                  className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)] mt-0.5"
                  aria-hidden="true"
                />
                <span>{lim}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
