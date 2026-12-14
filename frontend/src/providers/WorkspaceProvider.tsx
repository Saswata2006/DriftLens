"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useSyncExternalStore,
} from "react";
import { useQuery } from "@tanstack/react-query";
import { driftLensApi } from "@/lib/api/client";
import { queryKeys } from "@/lib/query/keys";
import type { ModelResponse, MonitoringRunSummary } from "@/lib/schemas/api";

const SELECTION_STORAGE_KEY = "driftlens-workspace-selection";
const WORKSPACE_CHANGE_EVENT = "driftlens-workspace-change";

interface StoredSelection {
  modelId: string | null;
  versionId: string | null;
  runId: string | null;
}

const EMPTY_SELECTION: StoredSelection = {
  modelId: null,
  versionId: null,
  runId: null,
};

let cachedRawSelection: string | null | undefined;
let cachedSelectionObj: StoredSelection = EMPTY_SELECTION;

function getStoredSelectionSnapshot(): StoredSelection {
  if (typeof window === "undefined") {
    return EMPTY_SELECTION;
  }
  try {
    const raw = window.localStorage.getItem(SELECTION_STORAGE_KEY);
    if (raw === cachedRawSelection) {
      return cachedSelectionObj;
    }
    cachedRawSelection = raw;
    if (!raw) {
      cachedSelectionObj = EMPTY_SELECTION;
      return cachedSelectionObj;
    }
    const parsed = JSON.parse(raw) as Partial<StoredSelection>;
    cachedSelectionObj = {
      modelId: typeof parsed.modelId === "string" ? parsed.modelId : null,
      versionId: typeof parsed.versionId === "string" ? parsed.versionId : null,
      runId: typeof parsed.runId === "string" ? parsed.runId : null,
    };
    return cachedSelectionObj;
  } catch {
    return cachedSelectionObj;
  }
}

function getServerSelectionSnapshot(): StoredSelection {
  return EMPTY_SELECTION;
}

function subscribeSelection(onStoreChange: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const handler = () => onStoreChange();
  window.addEventListener("storage", handler);
  window.addEventListener(WORKSPACE_CHANGE_EVENT, handler);
  return () => {
    window.removeEventListener("storage", handler);
    window.removeEventListener(WORKSPACE_CHANGE_EVENT, handler);
  };
}

function writeStoredSelection(next: StoredSelection) {
  const serialized = JSON.stringify(next);
  cachedRawSelection = serialized;
  cachedSelectionObj = next;
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(SELECTION_STORAGE_KEY, serialized);
  } catch {
    // Ignore storage errors in restricted environments
  }
  window.dispatchEvent(new Event(WORKSPACE_CHANGE_EVENT));
}

interface WorkspaceContextValue {
  selectedModelId: string | null;
  setSelectedModelId: (id: string | null) => void;
  selectedVersionId: string | null;
  setSelectedVersionId: (id: string | null) => void;
  selectedRunId: string | null;
  setSelectedRunId: (id: string | null) => void;
  syncRunContext: (ctx: { modelId: string; versionId: string; runId: string }) => void;
  models: ModelResponse[];
  runs: MonitoringRunSummary[];
  isLoadingModels: boolean;
  isLoadingRuns: boolean;
}

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(undefined);

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const stored = useSyncExternalStore(
    subscribeSelection,
    getStoredSelectionSnapshot,
    getServerSelectionSnapshot
  );

  const selectedModelId = stored.modelId;
  const selectedVersionId = stored.versionId;
  const selectedRunId = stored.runId;

  const modelsQuery = useQuery({
    queryKey: queryKeys.models,
    queryFn: ({ signal }) => driftLensApi.listModels(signal),
  });

  const models = useMemo(() => modelsQuery.data?.items ?? [], [modelsQuery.data]);

  // Revalidate saved modelId against actual registry once loaded
  const effectiveModelId = useMemo(() => {
    if (!selectedModelId) return null;
    if (modelsQuery.isSuccess) {
      return models.some((m) => m.model_id === selectedModelId) ? selectedModelId : null;
    }
    return selectedModelId;
  }, [selectedModelId, models, modelsQuery.isSuccess]);

  const modelDetailQuery = useQuery({
    queryKey: queryKeys.modelDetail(effectiveModelId ?? ""),
    queryFn: ({ signal }) => driftLensApi.getModel(effectiveModelId!, signal),
    enabled: Boolean(effectiveModelId),
  });

  // Revalidate saved versionId against selected model's versions
  const effectiveVersionId = useMemo(() => {
    if (!effectiveModelId || !selectedVersionId) return null;
    if (modelDetailQuery.isSuccess) {
      const versions = modelDetailQuery.data.versions;
      return versions.some((v) => v.version_id === selectedVersionId) ? selectedVersionId : null;
    }
    return selectedVersionId;
  }, [effectiveModelId, selectedVersionId, modelDetailQuery.isSuccess, modelDetailQuery.data]);

  const runsQuery = useQuery({
    queryKey: queryKeys.runs({ modelId: effectiveModelId, versionId: effectiveVersionId }),
    queryFn: ({ signal }) =>
      driftLensApi.listRuns(
        { modelId: effectiveModelId, versionId: effectiveVersionId, limit: 50 },
        signal
      ),
  });

  const runs = useMemo(() => runsQuery.data?.items ?? [], [runsQuery.data]);

  const effectiveRunId = useMemo(() => {
    if (runsQuery.isSuccess) {
      if (selectedRunId && runs.some((r) => r.run_id === selectedRunId)) {
        return selectedRunId;
      }
      return runs.length > 0 ? runs[0].run_id : null;
    }
    return selectedRunId;
  }, [selectedRunId, runs, runsQuery.isSuccess]);

  // Prune stale localStorage selection once registry responses confirm invalidity
  useEffect(() => {
    if (!modelsQuery.isSuccess && !runsQuery.isSuccess) return;
    if (
      effectiveModelId !== selectedModelId ||
      effectiveVersionId !== selectedVersionId ||
      effectiveRunId !== selectedRunId
    ) {
      const nextSerialized = JSON.stringify({
        modelId: effectiveModelId,
        versionId: effectiveVersionId,
        runId: effectiveRunId,
      });
      if (nextSerialized !== cachedRawSelection) {
        writeStoredSelection({
          modelId: effectiveModelId,
          versionId: effectiveVersionId,
          runId: effectiveRunId,
        });
      }
    }
  }, [
    modelsQuery.isSuccess,
    runsQuery.isSuccess,
    effectiveModelId,
    effectiveVersionId,
    effectiveRunId,
    selectedModelId,
    selectedVersionId,
    selectedRunId,
  ]);

  const setSelectedModelId = useCallback((id: string | null) => {
    writeStoredSelection({ modelId: id, versionId: null, runId: null });
  }, []);

  const setSelectedVersionId = useCallback(
    (id: string | null) => {
      writeStoredSelection({ modelId: effectiveModelId, versionId: id, runId: null });
    },
    [effectiveModelId]
  );

  const setSelectedRunId = useCallback(
    (id: string | null) => {
      writeStoredSelection({
        modelId: effectiveModelId,
        versionId: effectiveVersionId,
        runId: id,
      });
    },
    [effectiveModelId, effectiveVersionId]
  );

  const syncRunContext = useCallback(
    (ctx: { modelId: string; versionId: string; runId: string }) => {
      writeStoredSelection({
        modelId: ctx.modelId,
        versionId: ctx.versionId,
        runId: ctx.runId,
      });
    },
    []
  );

  return (
    <WorkspaceContext.Provider
      value={{
        selectedModelId: effectiveModelId,
        setSelectedModelId,
        selectedVersionId: effectiveVersionId,
        setSelectedVersionId,
        selectedRunId: effectiveRunId,
        setSelectedRunId,
        syncRunContext,
        models,
        runs,
        isLoadingModels: modelsQuery.isLoading,
        isLoadingRuns: runsQuery.isLoading,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used within WorkspaceProvider");
  }
  return ctx;
}
