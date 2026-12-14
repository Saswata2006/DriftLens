"use client";

import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Boxes, CheckCircle2, Code2, Plus, Search } from "lucide-react";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingSkeleton } from "@/components/shared/LoadingSkeleton";
import { PageHeader } from "@/components/shared/PageHeader";
import { SectionCard } from "@/components/shared/SectionCard";
import { Button } from "@/components/ui/Button";
import { DriftLensApiError, driftLensApi } from "@/lib/api/client";
import { formatTimestamp } from "@/lib/formatters/metrics";
import { queryKeys } from "@/lib/query/keys";
import {
  dataContractSchema,
  type DataContract,
  type ModelResponse,
  type ModelVersionResponse,
} from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";
import { useWorkspace } from "@/providers/WorkspaceProvider";

function parseCsvList(raw: string): string[] {
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function parseLabel(raw: string): string | number {
  const trimmed = raw.trim();
  if (trimmed !== "" && !Number.isNaN(Number(trimmed))) {
    return Number(trimmed);
  }
  return trimmed;
}

export function validateContractDraft(contract: DataContract): string | null {
  if (contract.numerical_features.length === 0 && contract.categorical_features.length === 0) {
    return "Declare at least one numerical or categorical feature.";
  }
  const numSet = new Set(contract.numerical_features);
  const catSet = new Set(contract.categorical_features);
  if (numSet.size !== contract.numerical_features.length) {
    return "Numerical features contain duplicate column names.";
  }
  if (catSet.size !== contract.categorical_features.length) {
    return "Categorical features contain duplicate column names.";
  }
  for (const col of numSet) {
    if (catSet.has(col)) {
      return `Column '${col}' cannot be both numerical and categorical.`;
    }
  }
  if (contract.positive_label === contract.negative_label) {
    return "Positive and negative labels must be distinct.";
  }
  const allFeatures = new Set([...numSet, ...catSet]);
  const metaRoles: Array<[string, string | null | undefined]> = [
    ["record_id_column", contract.record_id_column],
    ["probability_column", contract.probability_column],
    ["prediction_column", contract.prediction_column],
    ["ground_truth_column", contract.ground_truth_column],
    ["timestamp_column", contract.timestamp_column],
  ];
  for (const [role, col] of metaRoles) {
    if (col && allFeatures.has(col)) {
      return `Metadata column '${col}' (${role}) must be excluded from feature lists.`;
    }
  }
  if (
    contract.monitoring_mode === "features_and_predictions" &&
    (!contract.probability_column || !contract.prediction_column)
  ) {
    return "Mode 'features_and_predictions' requires probability_column and prediction_column.";
  }
  if (
    contract.monitoring_mode === "full" &&
    (!contract.probability_column ||
      !contract.prediction_column ||
      !contract.ground_truth_column)
  ) {
    return "Mode 'full' requires probability_column, prediction_column, and ground_truth_column.";
  }
  return null;
}

export function ModelRegistryView() {
  const queryClient = useQueryClient();
  const {
    models,
    isLoadingModels,
    selectedModelId,
    setSelectedModelId,
    selectedVersionId,
    setSelectedVersionId,
  } = useWorkspace();

  const [searchQuery, setSearchQuery] = useState("");
  const [showModelForm, setShowModelForm] = useState(false);
  const [showVersionForm, setShowVersionForm] = useState(false);

  // Model registration state
  const [modelName, setModelName] = useState("");
  const [modelIdInput, setModelIdInput] = useState("");
  const [modelDescription, setModelDescription] = useState("");
  const [modelNameError, setModelNameError] = useState<string | null>(null);
  const [modelSubmitSuccess, setModelSubmitSuccess] = useState<string | null>(null);

  // Version registration state
  const [versionStr, setVersionStr] = useState("1.0.0");
  const [versionIdInput, setVersionIdInput] = useState("");
  const [monitoringMode, setMonitoringMode] = useState<
    "features_only" | "features_and_predictions" | "full"
  >("full");
  const [numericalRaw, setNumericalRaw] = useState(
    "age, income, loan_amount, credit_score, employment_years, debt_to_income"
  );
  const [categoricalRaw, setCategoricalRaw] = useState("employment_type, loan_purpose");
  const [probabilityCol, setProbabilityCol] = useState("probability");
  const [predictionCol, setPredictionCol] = useState("prediction");
  const [groundTruthCol, setGroundTruthCol] = useState("actual");
  const [recordIdCol, setRecordIdCol] = useState("record_id");
  const [timestampCol, setTimestampCol] = useState("timestamp");
  const [positiveLabel, setPositiveLabel] = useState("1");
  const [negativeLabel, setNegativeLabel] = useState("0");
  const [advancedJsonMode, setAdvancedJsonMode] = useState(false);
  const [advancedJsonText, setAdvancedJsonText] = useState("");
  const [versionValidationError, setVersionValidationError] = useState<string | null>(null);
  const [versionSubmitSuccess, setVersionSubmitSuccess] = useState<string | null>(null);

  const activeModelId = useMemo(() => {
    if (selectedModelId && models.some((m) => m.model_id === selectedModelId)) {
      return selectedModelId;
    }
    return models[0]?.model_id ?? null;
  }, [selectedModelId, models]);

  const modelDetailQuery = useQuery({
    queryKey: queryKeys.modelDetail(activeModelId ?? ""),
    queryFn: ({ signal }) => driftLensApi.getModel(activeModelId!, signal),
    enabled: Boolean(activeModelId),
  });

  const filteredModels = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return models;
    return models.filter(
      (m) =>
        m.name.toLowerCase().includes(q) ||
        m.model_id.toLowerCase().includes(q) ||
        (m.description ?? "").toLowerCase().includes(q)
    );
  }, [models, searchQuery]);

  const registerModelMutation = useMutation({
    mutationFn: driftLensApi.registerModel,
    onSuccess: async (created: ModelResponse) => {
      setModelSubmitSuccess(`Registered model '${created.name}' (${created.model_id}).`);
      setModelName("");
      setModelIdInput("");
      setModelDescription("");
      setShowModelForm(false);
      await queryClient.invalidateQueries({ queryKey: queryKeys.models });
      setSelectedModelId(created.model_id);
    },
  });

  const registerVersionMutation = useMutation({
    mutationFn: ({
      modelId,
      payload,
    }: {
      modelId: string;
      payload: Parameters<typeof driftLensApi.registerModelVersion>[1];
    }) => driftLensApi.registerModelVersion(modelId, payload),
    onSuccess: async (created: ModelVersionResponse) => {
      setVersionSubmitSuccess(`Registered version '${created.version}' (${created.version_id}).`);
      setShowVersionForm(false);
      await queryClient.invalidateQueries({
        queryKey: queryKeys.modelDetail(created.model_id),
      });
      setSelectedVersionId(created.version_id);
    },
  });

  const buildContractFromGuided = (): DataContract => ({
    task_type: "binary_classification",
    monitoring_mode: monitoringMode,
    numerical_features: parseCsvList(numericalRaw),
    categorical_features: parseCsvList(categoricalRaw),
    probability_column: probabilityCol.trim() || null,
    prediction_column: predictionCol.trim() || null,
    ground_truth_column: groundTruthCol.trim() || null,
    record_id_column: recordIdCol.trim() || null,
    timestamp_column: timestampCol.trim() || null,
    positive_label: parseLabel(positiveLabel),
    negative_label: parseLabel(negativeLabel),
  });

  const handleToggleAdvancedJson = () => {
    if (!advancedJsonMode) {
      setAdvancedJsonText(JSON.stringify(buildContractFromGuided(), null, 2));
      setAdvancedJsonMode(true);
    } else {
      try {
        const parsed = dataContractSchema.parse(JSON.parse(advancedJsonText));
        setMonitoringMode(parsed.monitoring_mode);
        setNumericalRaw(parsed.numerical_features.join(", "));
        setCategoricalRaw(parsed.categorical_features.join(", "));
        setProbabilityCol(parsed.probability_column ?? "");
        setPredictionCol(parsed.prediction_column ?? "");
        setGroundTruthCol(parsed.ground_truth_column ?? "");
        setRecordIdCol(parsed.record_id_column ?? "");
        setTimestampCol(parsed.timestamp_column ?? "");
        setPositiveLabel(String(parsed.positive_label));
        setNegativeLabel(String(parsed.negative_label));
        setVersionValidationError(null);
      } catch {
        // Keep guided fields if JSON is incomplete while switching back
      }
      setAdvancedJsonMode(false);
    }
  };

  const handleModelSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (registerModelMutation.isPending) return;
    setModelNameError(null);
    setModelSubmitSuccess(null);

    const trimmedName = modelName.trim();
    if (!trimmedName) {
      setModelNameError("Model name is required.");
      return;
    }

    registerModelMutation.mutate({
      name: trimmedName,
      model_id: modelIdInput.trim() || undefined,
      description: modelDescription.trim() || null,
      task_type: "binary_classification",
      metadata: {},
    });
  };

  const handleVersionSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeModelId || registerVersionMutation.isPending) return;
    setVersionValidationError(null);
    setVersionSubmitSuccess(null);

    const trimmedVer = versionStr.trim();
    if (!trimmedVer) {
      setVersionValidationError("Version string is required (e.g. 1.0.0).");
      return;
    }

    let contract: DataContract;
    try {
      const rawContract = advancedJsonMode
        ? JSON.parse(advancedJsonText)
        : buildContractFromGuided();
      contract = dataContractSchema.parse(rawContract);
    } catch (err) {
      setVersionValidationError(
        err instanceof Error ? err.message : "Invalid data contract JSON."
      );
      return;
    }

    const consistencyErr = validateContractDraft(contract);
    if (consistencyErr) {
      setVersionValidationError(consistencyErr);
      return;
    }

    registerVersionMutation.mutate({
      modelId: activeModelId,
      payload: {
        version: trimmedVer,
        version_id: versionIdInput.trim() || undefined,
        data_contract: contract,
        metadata: {},
      },
    });
  };

  const detail = modelDetailQuery.data;
  const activeVersion = useMemo(() => {
    if (!detail || detail.versions.length === 0) return null;
    if (selectedVersionId) {
      const found = detail.versions.find((v) => v.version_id === selectedVersionId);
      if (found) return found;
    }
    return detail.versions[0];
  }, [detail, selectedVersionId]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Model Registry"
        description="Register binary classification models and versioned monitoring data contracts. DriftLens stores monitoring schemas only and never hosts pickle files or model weights."
        actions={
          <Button
            variant="primary"
            size="sm"
            onClick={() => {
              setShowModelForm((v) => !v);
              setModelSubmitSuccess(null);
            }}
            data-testid="toggle-register-model"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            {showModelForm ? "Close Form" : "Register Model"}
          </Button>
        }
      />

      {modelSubmitSuccess ? (
        <div
          role="status"
          className="rounded-md border border-[var(--status-healthy)]/40 bg-[var(--status-healthy-bg)] px-4 py-2.5 text-xs text-[var(--status-healthy)] flex items-center gap-2"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{modelSubmitSuccess}</span>
        </div>
      ) : null}

      {showModelForm ? (
        <SectionCard
          title="Register Monitoring Model"
          description="Creates a model entry via POST /api/v1/models (task_type is fixed to binary_classification)."
        >
          <form onSubmit={handleModelSubmit} className="space-y-4" noValidate>
            {registerModelMutation.isError ? (
              <ErrorState
                title={
                  registerModelMutation.error instanceof DriftLensApiError &&
                  registerModelMutation.error.status === 409
                    ? "Model ID conflict (HTTP 409)"
                    : "Registration failed"
                }
                message={registerModelMutation.error.message}
              />
            ) : null}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label
                  htmlFor="model-name-input"
                  className="block text-xs font-medium text-[var(--text-primary)]"
                >
                  Model Name <span className="text-[var(--status-critical)]">*</span>
                </label>
                <input
                  id="model-name-input"
                  type="text"
                  required
                  value={modelName}
                  onChange={(e) => setModelName(e.target.value)}
                  placeholder="e.g. Loan Default Risk Classifier"
                  aria-invalid={Boolean(modelNameError)}
                  aria-describedby={modelNameError ? "model-name-error" : undefined}
                  className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-sm text-[var(--text-primary)]"
                />
                {modelNameError ? (
                  <p id="model-name-error" className="text-xs text-[var(--status-critical)]">
                    {modelNameError}
                  </p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="model-id-input"
                  className="block text-xs font-medium text-[var(--text-primary)]"
                >
                  Model Identifier (optional)
                </label>
                <input
                  id="model-id-input"
                  type="text"
                  value={modelIdInput}
                  onChange={(e) => setModelIdInput(e.target.value)}
                  placeholder="Auto-generated if blank (e.g. loan_default_v1)"
                  className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-sm font-mono-tech text-[var(--text-primary)]"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="md:col-span-2 space-y-1.5">
                <label
                  htmlFor="model-desc-input"
                  className="block text-xs font-medium text-[var(--text-primary)]"
                >
                  Description
                </label>
                <input
                  id="model-desc-input"
                  type="text"
                  value={modelDescription}
                  onChange={(e) => setModelDescription(e.target.value)}
                  placeholder="Tabular credit risk monitoring contract"
                  className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-sm text-[var(--text-primary)]"
                />
              </div>
              <div className="space-y-1.5">
                <span className="block text-xs font-medium text-[var(--text-primary)]">
                  Task Type
                </span>
                <div className="h-9 flex items-center rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 text-xs font-mono-tech text-[var(--text-secondary)]">
                  binary_classification
                </div>
              </div>
            </div>

            <div className="flex items-center justify-end gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowModelForm(false)}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={registerModelMutation.isPending}
                data-testid="submit-register-model"
              >
                {registerModelMutation.isPending ? "Registering..." : "Create Model"}
              </Button>
            </div>
          </form>
        </SectionCard>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Registered Models List */}
        <div className="lg:col-span-5 space-y-4">
          <SectionCard
            title={`Registered Models (${models.length})`}
            description="Select a model to inspect versions and data contracts."
          >
            <div className="space-y-3">
              <div className="relative">
                <Search
                  className="h-3.5 w-3.5 text-[var(--text-muted)] absolute left-3 top-1/2 -translate-y-1/2"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  aria-label="Search models"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter by model ID or name..."
                  className="h-8 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] pl-8 pr-3 text-xs text-[var(--text-primary)]"
                />
              </div>

              {isLoadingModels ? (
                <LoadingSkeleton rows={3} />
              ) : filteredModels.length === 0 ? (
                <EmptyState
                  icon={<Boxes className="h-5 w-5" aria-hidden="true" />}
                  title={models.length === 0 ? "No models registered" : "No matching models"}
                  description={
                    models.length === 0
                      ? "Register a binary classification model to configure monitoring data contracts."
                      : "Adjust your search filter."
                  }
                  actions={
                    models.length === 0 ? (
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={() => setShowModelForm(true)}
                      >
                        Register First Model
                      </Button>
                    ) : undefined
                  }
                />
              ) : (
                <ul className="space-y-2" aria-label="Models list">
                  {filteredModels.map((m) => {
                    const isSelected = m.model_id === activeModelId;
                    return (
                      <li key={m.model_id}>
                        <button
                          type="button"
                          onClick={() => setSelectedModelId(m.model_id)}
                          className={cn(
                            "w-full text-left rounded-md border p-3 transition-colors cursor-pointer",
                            isSelected
                              ? "border-[var(--accent-primary)] bg-[var(--accent-primary-muted)]"
                              : "border-[var(--border-subtle)] bg-[var(--bg-app)] hover:bg-[var(--bg-elevated)]"
                          )}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-semibold text-[var(--text-primary)] truncate">
                              {m.name}
                            </span>
                            <span className="rounded bg-[var(--bg-elevated)] px-1.5 py-0.5 text-[10px] font-mono-tech text-[var(--text-secondary)]">
                              {m.task_type}
                            </span>
                          </div>
                          <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--text-secondary)]">
                            <span className="font-mono-tech">{m.model_id}</span>
                            <span className="font-mono-tech text-[11px]">
                              {formatTimestamp(m.created_at)}
                            </span>
                          </div>
                          {m.description ? (
                            <p className="mt-1.5 text-xs text-[var(--text-secondary)] line-clamp-2">
                              {m.description}
                            </p>
                          ) : null}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </SectionCard>
        </div>

        {/* Right: Selected Model Detail, Versions, and Contract */}
        <div className="lg:col-span-7 space-y-4">
          {!activeModelId ? (
            <EmptyState
              title="Select or register a model"
              description="Model version history and monitoring data contracts appear here once a model is selected."
            />
          ) : modelDetailQuery.isLoading ? (
            <SectionCard title="Model Details">
              <LoadingSkeleton rows={5} />
            </SectionCard>
          ) : modelDetailQuery.isError ? (
            <ErrorState
              title="Failed to load model details"
              message={modelDetailQuery.error.message}
              onRetry={() => modelDetailQuery.refetch()}
            />
          ) : detail ? (
            <>
              <SectionCard
                title={`${detail.name} (${detail.model_id})`}
                description={detail.description ?? "No description provided."}
                actions={
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => {
                      setShowVersionForm((v) => !v);
                      setVersionSubmitSuccess(null);
                    }}
                    data-testid="toggle-register-version"
                  >
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    {showVersionForm ? "Close Version Form" : "Register Version"}
                  </Button>
                }
              >
                <div className="space-y-4">
                  {versionSubmitSuccess ? (
                    <div
                      role="status"
                      className="rounded-md border border-[var(--status-healthy)]/40 bg-[var(--status-healthy-bg)] px-3 py-2 text-xs text-[var(--status-healthy)] flex items-center gap-2"
                    >
                      <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>{versionSubmitSuccess}</span>
                    </div>
                  ) : null}

                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                    <div>
                      <div className="text-[var(--text-muted)]">Model ID</div>
                      <div className="font-mono-tech text-[var(--text-primary)] mt-0.5">
                        {detail.model_id}
                      </div>
                    </div>
                    <div>
                      <div className="text-[var(--text-muted)]">Task Type</div>
                      <div className="font-mono-tech text-[var(--text-primary)] mt-0.5">
                        {detail.task_type}
                      </div>
                    </div>
                    <div>
                      <div className="text-[var(--text-muted)]">Created</div>
                      <div className="font-mono-tech text-[var(--text-primary)] mt-0.5">
                        {formatTimestamp(detail.created_at)}
                      </div>
                    </div>
                  </div>

                  {/* Versions list */}
                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                      Versions ({detail.versions.length})
                    </h3>
                    {detail.versions.length === 0 ? (
                      <div className="rounded-md border border-dashed border-[var(--border-subtle)] p-4 text-xs text-[var(--text-secondary)]">
                        No versions registered yet. Register a version with a data contract to run CSV monitoring.
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-2">
                        {detail.versions.map((ver) => {
                          const active = ver.version_id === activeVersion?.version_id;
                          return (
                            <button
                              key={ver.version_id}
                              type="button"
                              onClick={() => setSelectedVersionId(ver.version_id)}
                              className={cn(
                                "rounded-md border px-3 py-1.5 text-xs font-mono-tech cursor-pointer",
                                active
                                  ? "border-[var(--accent-primary)] bg-[var(--accent-primary-muted)] text-[var(--accent-primary)]"
                                  : "border-[var(--border-subtle)] bg-[var(--bg-app)] text-[var(--text-primary)] hover:bg-[var(--bg-elevated)]"
                              )}
                            >
                              {ver.version} ({ver.version_id})
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {/* Selected Version Contract Inspection */}
                  {activeVersion ? (
                    <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3 space-y-2">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-[var(--text-primary)]">
                          Data Contract — Version {activeVersion.version}
                        </span>
                        <span className="font-mono-tech text-[var(--accent-primary)]">
                          {activeVersion.data_contract.monitoring_mode}
                        </span>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                        <div>
                          <span className="text-[var(--text-muted)]">Numerical features: </span>
                          <span className="font-mono-tech">
                            {activeVersion.data_contract.numerical_features.join(", ") || "None"}
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--text-muted)]">Categorical features: </span>
                          <span className="font-mono-tech">
                            {activeVersion.data_contract.categorical_features.join(", ") || "None"}
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--text-muted)]">Probability / Pred: </span>
                          <span className="font-mono-tech">
                            {activeVersion.data_contract.probability_column ?? "—"} /{" "}
                            {activeVersion.data_contract.prediction_column ?? "—"}
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--text-muted)]">Ground truth / ID: </span>
                          <span className="font-mono-tech">
                            {activeVersion.data_contract.ground_truth_column ?? "—"} /{" "}
                            {activeVersion.data_contract.record_id_column ?? "—"}
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--text-muted)]">Labels (neg / pos): </span>
                          <span className="font-mono-tech">
                            {String(activeVersion.data_contract.negative_label)} /{" "}
                            {String(activeVersion.data_contract.positive_label)}
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--text-muted)]">Timestamp col: </span>
                          <span className="font-mono-tech">
                            {activeVersion.data_contract.timestamp_column ?? "—"}
                          </span>
                        </div>
                      </div>
                    </div>
                  ) : null}
                </div>
              </SectionCard>

              {/* Register Version Form */}
              {showVersionForm ? (
                <SectionCard
                  title={`Register Version for ${detail.model_id}`}
                  description="POST /api/v1/models/{model_id}/versions — configure the explicit monitoring data contract."
                  actions={
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={handleToggleAdvancedJson}
                    >
                      <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
                      {advancedJsonMode ? "Guided Builder" : "Advanced JSON"}
                    </Button>
                  }
                >
                  <form onSubmit={handleVersionSubmit} className="space-y-4" noValidate>
                    {versionValidationError ? (
                      <ErrorState title="Contract validation error" message={versionValidationError} />
                    ) : null}
                    {registerVersionMutation.isError ? (
                      <ErrorState
                        title={
                          registerVersionMutation.error instanceof DriftLensApiError &&
                          registerVersionMutation.error.status === 409
                            ? "Version conflict (HTTP 409)"
                            : "Version registration failed"
                        }
                        message={registerVersionMutation.error.message}
                      />
                    ) : null}

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <div className="space-y-1.5">
                        <label
                          htmlFor="version-str-input"
                          className="block text-xs font-medium text-[var(--text-primary)]"
                        >
                          Version <span className="text-[var(--status-critical)]">*</span>
                        </label>
                        <input
                          id="version-str-input"
                          type="text"
                          required
                          value={versionStr}
                          onChange={(e) => setVersionStr(e.target.value)}
                          className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-sm font-mono-tech text-[var(--text-primary)]"
                        />
                      </div>
                      <div className="space-y-1.5">
                        <label
                          htmlFor="version-id-input"
                          className="block text-xs font-medium text-[var(--text-primary)]"
                        >
                          Version ID (optional)
                        </label>
                        <input
                          id="version-id-input"
                          type="text"
                          value={versionIdInput}
                          onChange={(e) => setVersionIdInput(e.target.value)}
                          placeholder="Auto-generated if blank"
                          className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-sm font-mono-tech text-[var(--text-primary)]"
                        />
                      </div>
                    </div>

                    {advancedJsonMode ? (
                      <div className="space-y-1.5">
                        <label
                          htmlFor="contract-json-editor"
                          className="block text-xs font-medium text-[var(--text-primary)]"
                        >
                          Data Contract JSON
                        </label>
                        <textarea
                          id="contract-json-editor"
                          rows={12}
                          value={advancedJsonText}
                          onChange={(e) => setAdvancedJsonText(e.target.value)}
                          className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3 text-xs font-mono-tech text-[var(--text-primary)]"
                        />
                      </div>
                    ) : (
                      <div className="space-y-4">
                        <div className="space-y-1.5">
                          <label
                            htmlFor="monitoring-mode-select"
                            className="block text-xs font-medium text-[var(--text-primary)]"
                          >
                            Monitoring Mode
                          </label>
                          <select
                            id="monitoring-mode-select"
                            value={monitoringMode}
                            onChange={(e) =>
                              setMonitoringMode(
                                e.target.value as
                                  | "features_only"
                                  | "features_and_predictions"
                                  | "full"
                              )
                            }
                            className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                          >
                            <option value="full">full (features + outputs + ground truth)</option>
                            <option value="features_and_predictions">
                              features_and_predictions (unlabeled production)
                            </option>
                            <option value="features_only">
                              features_only (input drift only)
                            </option>
                          </select>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                          <div className="space-y-1.5">
                            <label
                              htmlFor="num-features-input"
                              className="block text-xs font-medium text-[var(--text-primary)]"
                            >
                              Numerical Features (comma-separated)
                            </label>
                            <input
                              id="num-features-input"
                              type="text"
                              value={numericalRaw}
                              onChange={(e) => setNumericalRaw(e.target.value)}
                              className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                            />
                          </div>
                          <div className="space-y-1.5">
                            <label
                              htmlFor="cat-features-input"
                              className="block text-xs font-medium text-[var(--text-primary)]"
                            >
                              Categorical Features (comma-separated)
                            </label>
                            <input
                              id="cat-features-input"
                              type="text"
                              value={categoricalRaw}
                              onChange={(e) => setCategoricalRaw(e.target.value)}
                              className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                            />
                          </div>
                        </div>

                        {monitoringMode !== "features_only" ? (
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                            <div className="space-y-1.5">
                              <label
                                htmlFor="prob-col-input"
                                className="block text-xs font-medium text-[var(--text-primary)]"
                              >
                                Probability Column *
                              </label>
                              <input
                                id="prob-col-input"
                                type="text"
                                value={probabilityCol}
                                onChange={(e) => setProbabilityCol(e.target.value)}
                                className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                              />
                            </div>
                            <div className="space-y-1.5">
                              <label
                                htmlFor="pred-col-input"
                                className="block text-xs font-medium text-[var(--text-primary)]"
                              >
                                Prediction Column *
                              </label>
                              <input
                                id="pred-col-input"
                                type="text"
                                value={predictionCol}
                                onChange={(e) => setPredictionCol(e.target.value)}
                                className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                              />
                            </div>
                            <div className="space-y-1.5">
                              <label
                                htmlFor="gt-col-input"
                                className="block text-xs font-medium text-[var(--text-primary)]"
                              >
                                Ground-Truth Column{" "}
                                {monitoringMode === "full" ? "*" : "(optional)"}
                              </label>
                              <input
                                id="gt-col-input"
                                type="text"
                                value={groundTruthCol}
                                onChange={(e) => setGroundTruthCol(e.target.value)}
                                className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                              />
                            </div>
                          </div>
                        ) : null}

                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                          <div className="space-y-1.5">
                            <label
                              htmlFor="id-col-input"
                              className="block text-xs font-medium text-[var(--text-primary)]"
                            >
                              Record ID Col
                            </label>
                            <input
                              id="id-col-input"
                              type="text"
                              value={recordIdCol}
                              onChange={(e) => setRecordIdCol(e.target.value)}
                              className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                            />
                          </div>
                          <div className="space-y-1.5">
                            <label
                              htmlFor="ts-col-input"
                              className="block text-xs font-medium text-[var(--text-primary)]"
                            >
                              Timestamp Col
                            </label>
                            <input
                              id="ts-col-input"
                              type="text"
                              value={timestampCol}
                              onChange={(e) => setTimestampCol(e.target.value)}
                              className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                            />
                          </div>
                          <div className="space-y-1.5">
                            <label
                              htmlFor="pos-label-input"
                              className="block text-xs font-medium text-[var(--text-primary)]"
                            >
                              Positive Label
                            </label>
                            <input
                              id="pos-label-input"
                              type="text"
                              value={positiveLabel}
                              onChange={(e) => setPositiveLabel(e.target.value)}
                              className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                            />
                          </div>
                          <div className="space-y-1.5">
                            <label
                              htmlFor="neg-label-input"
                              className="block text-xs font-medium text-[var(--text-primary)]"
                            >
                              Negative Label
                            </label>
                            <input
                              id="neg-label-input"
                              type="text"
                              value={negativeLabel}
                              onChange={(e) => setNegativeLabel(e.target.value)}
                              className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 text-xs font-mono-tech text-[var(--text-primary)]"
                            />
                          </div>
                        </div>
                      </div>
                    )}

                    <div className="flex justify-end gap-2">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setShowVersionForm(false)}
                      >
                        Cancel
                      </Button>
                      <Button
                        type="submit"
                        variant="primary"
                        size="sm"
                        disabled={registerVersionMutation.isPending}
                        data-testid="submit-register-version"
                      >
                        {registerVersionMutation.isPending
                          ? "Registering..."
                          : "Register Version"}
                      </Button>
                    </div>
                  </form>
                </SectionCard>
              ) : null}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
