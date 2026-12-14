"use client";

import React from "react";
import { useApiConnectivity } from "@/hooks/useApiConnectivity";
import { cn } from "@/lib/utils/cn";

export function ApiConnectionIndicator({ compact = false }: { compact?: boolean }) {
  const { state, databaseStatus, errorMessage } = useApiConnectivity();

  const meta = {
    connected: {
      label: compact ? "API Online" : `API Connected (DB: ${databaseStatus ?? "ok"})`,
      dotColor: "var(--status-healthy)",
      textColor: "var(--status-healthy)",
    },
    degraded: {
      label: "API Degraded",
      dotColor: "var(--status-warning)",
      textColor: "var(--status-warning)",
    },
    disconnected: {
      label: "API Offline",
      dotColor: "var(--status-critical)",
      textColor: "var(--status-critical)",
    },
    checking: {
      label: "Checking API...",
      dotColor: "var(--text-muted)",
      textColor: "var(--text-secondary)",
    },
  }[state];

  return (
    <div
      data-testid="api-connection-indicator"
      data-connectivity={state}
      title={errorMessage ?? meta.label}
      className={cn(
        "inline-flex items-center gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1 text-xs font-medium whitespace-nowrap"
      )}
    >
      <span
        aria-hidden="true"
        style={{ backgroundColor: meta.dotColor }}
        className="h-2 w-2 rounded-full shrink-0"
      />
      <span style={{ color: meta.textColor }}>{meta.label}</span>
    </div>
  );
}
