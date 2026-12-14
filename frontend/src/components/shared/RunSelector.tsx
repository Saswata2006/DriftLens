"use client";

import React from "react";
import { usePathname, useRouter } from "next/navigation";
import { useWorkspace } from "@/providers/WorkspaceProvider";

export function RunSelector() {
  const router = useRouter();
  const pathname = usePathname();
  const { runs, selectedRunId, setSelectedRunId, isLoadingRuns } = useWorkspace();

  const handleChange = (nextRunId: string) => {
    const resolved = nextRunId || null;
    setSelectedRunId(resolved);
    if (resolved && pathname.startsWith("/runs/") && pathname !== "/runs/new") {
      const segments = pathname.split("/");
      // /runs/{id} or /runs/{id}/{subpage}
      const subpage = segments[3] ? `/${segments[3]}` : "";
      router.push(`/runs/${encodeURIComponent(resolved)}${subpage}`);
    }
  };

  return (
    <label className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
      <span className="hidden sm:inline">Run</span>
      <select
        aria-label="Select monitoring run"
        disabled={isLoadingRuns || runs.length === 0}
        value={selectedRunId ?? ""}
        onChange={(e) => handleChange(e.target.value)}
        className="h-8 max-w-[180px] rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2 text-xs text-[var(--text-primary)] font-mono-tech focus-visible:outline-2 disabled:opacity-60"
      >
        {runs.length === 0 ? (
          <option value="">No runs available</option>
        ) : (
          runs.map((r) => (
            <option key={r.run_id} value={r.run_id}>
              {r.run_id} ({r.overall_status})
            </option>
          ))
        )}
      </select>
    </label>
  );
}
