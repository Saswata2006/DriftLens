"use client";

import React from "react";
import { useWorkspace } from "@/providers/WorkspaceProvider";

export function ModelSelector() {
  const { models, selectedModelId, setSelectedModelId, isLoadingModels } = useWorkspace();

  return (
    <label className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
      <span className="hidden sm:inline">Model</span>
      <select
        aria-label="Select model"
        disabled={isLoadingModels}
        value={selectedModelId ?? ""}
        onChange={(e) => setSelectedModelId(e.target.value || null)}
        className="h-8 max-w-[160px] rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2 text-xs text-[var(--text-primary)] font-mono-tech focus-visible:outline-2"
      >
        <option value="">All models ({models.length})</option>
        {models.map((m) => (
          <option key={m.model_id} value={m.model_id}>
            {m.name} ({m.model_id})
          </option>
        ))}
      </select>
    </label>
  );
}
