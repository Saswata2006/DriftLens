export const queryKeys = {
  health: ["health"] as const,
  readiness: ["readiness"] as const,
  operationalMetrics: ["operationalMetrics"] as const,
  models: ["models"] as const,
  modelDetail: (modelId: string) => ["models", modelId] as const,
  runs: (filters?: { modelId?: string | null; versionId?: string | null }) =>
    ["runs", filters ?? {}] as const,
  runDetail: (runId: string) => ["runs", runId] as const,
  modelHistory: (params: {
    modelId: string;
    versionId?: string | null;
    limit?: number;
    offset?: number;
    sortOrder?: "asc" | "desc";
  }) => ["history", params] as const,
  demoScenarios: ["demo", "scenarios"] as const,
};
