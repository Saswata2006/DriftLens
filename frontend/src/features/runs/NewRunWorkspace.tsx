"use client";

import React, { useId, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  FlaskConical,
  Loader2,
  Play,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingSkeleton } from "@/components/shared/LoadingSkeleton";
import { PageHeader } from "@/components/shared/PageHeader";
import { SectionCard } from "@/components/shared/SectionCard";
import { Button } from "@/components/ui/Button";
import { BACKEND_UPLOAD_DEFAULTS, driftLensApi } from "@/lib/api/client";
import { formatInteger } from "@/lib/formatters/metrics";
import { queryKeys } from "@/lib/query/keys";
import type { DemoScenarioInfo, MonitoringRunDetail } from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";
import { useWorkspace } from "@/providers/WorkspaceProvider";
import {
  FLAGSHIP_SCENARIOS,
  classifyRunExecutionError,
  formatFileSize,
  getScenarioCategoryLabel,
  validateCombinedCsvFiles,
  validateOptionalJsonField,
} from "./runHelpers";

type ExecutionMode = "demo" | "upload";

interface CsvDropzoneProps {
  label: string;
  description: string;
  file: File | null;
  disabled: boolean;
  onSelect: (file: File | null) => void;
}

function CsvDropzone({
  label,
  description,
  file,
  disabled,
  onSelect,
}: CsvDropzoneProps) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    onSelect(files[0]);
  };

  return (
    <div className="space-y-1.5">
      <label
        htmlFor={inputId}
        className="block text-xs font-medium text-[var(--text-primary)]"
      >
        {label}
      </label>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          if (!disabled) {
            handleFiles(e.dataTransfer.files);
          }
        }}
        className={cn(
          "rounded-md border border-dashed p-4 transition-colors",
          isDragging
            ? "border-[var(--accent-primary)] bg-[var(--accent-primary-muted)]"
            : "border-[var(--border-subtle)] bg-[var(--bg-app)]",
          disabled && "opacity-60 pointer-events-none"
        )}
      >
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          accept=".csv,text/csv"
          disabled={disabled}
          onChange={(e) => handleFiles(e.target.files)}
          className="sr-only"
        />

        {file ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <FileSpreadsheet
                className="h-5 w-5 shrink-0 text-[var(--accent-primary)]"
                aria-hidden="true"
              />
              <div className="min-w-0">
                <p className="text-xs font-medium font-mono-tech text-[var(--text-primary)] truncate">
                  {file.name}
                </p>
                <p className="text-[11px] font-mono-tech text-[var(--text-secondary)]">
                  {formatFileSize(file.size)}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={disabled}
                onClick={() => inputRef.current?.click()}
              >
                <RefreshCw className="h-3.5 w-3.5 mr-1" aria-hidden="true" />
                Replace
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={disabled}
                aria-label={`Remove ${label}`}
                onClick={() => {
                  if (inputRef.current) inputRef.current.value = "";
                  onSelect(null);
                }}
              >
                <Trash2 className="h-3.5 w-3.5 mr-1" aria-hidden="true" />
                Remove
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="space-y-0.5">
              <p className="text-xs text-[var(--text-primary)]">{description}</p>
              <p className="text-[11px] text-[var(--text-muted)]">
                Drag and drop a `.csv` file here, or choose a file. Metadata only; contents are not loaded into browser memory.
              </p>
            </div>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={disabled}
              onClick={() => inputRef.current?.click()}
            >
              <Upload className="h-3.5 w-3.5 mr-1.5" aria-hidden="true" />
              Select CSV
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

export function NewRunWorkspace() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const {
    models,
    isLoadingModels,
    selectedModelId,
    selectedVersionId,
    syncRunContext,
  } = useWorkspace();

  const [mode, setMode] = useState<ExecutionMode>("demo");
  const [selectedScenario, setSelectedScenario] = useState<string>(
    "monitoring_performance_degradation"
  );
  const [scenarioFilter, setScenarioFilter] = useState<string>("all");

  // CSV upload state
  const [uploadModelId, setUploadModelId] = useState<string>(selectedModelId ?? "");
  const [uploadVersionId, setUploadVersionId] = useState<string>(
    selectedVersionId ?? ""
  );
  const [referenceFile, setReferenceFile] = useState<File | null>(null);
  const [currentFile, setCurrentFile] = useState<File | null>(null);
  const [driftConfigJson, setDriftConfigJson] = useState("");
  const [monitoringConfigJson, setMonitoringConfigJson] = useState("");
  const [sliceConfigJson, setSliceConfigJson] = useState("");
  const [alertConfigJson, setAlertConfigJson] = useState("");
  const [clientValidationError, setClientValidationError] = useState<string | null>(
    null
  );

  const effectiveUploadModelId = useMemo(() => {
    if (uploadModelId && models.some((m) => m.model_id === uploadModelId)) {
      return uploadModelId;
    }
    if (selectedModelId && models.some((m) => m.model_id === selectedModelId)) {
      return selectedModelId;
    }
    return models[0]?.model_id ?? "";
  }, [uploadModelId, selectedModelId, models]);

  const demoQuery = useQuery({
    queryKey: queryKeys.demoScenarios,
    queryFn: ({ signal }) => driftLensApi.listDemoScenarios(signal),
  });

  const modelDetailQuery = useQuery({
    queryKey: queryKeys.modelDetail(effectiveUploadModelId || "__none__"),
    queryFn: ({ signal }) => driftLensApi.getModel(effectiveUploadModelId, signal),
    enabled: Boolean(effectiveUploadModelId),
  });

  const availableVersions = useMemo(
    () => modelDetailQuery.data?.versions ?? [],
    [modelDetailQuery.data]
  );

  const effectiveUploadVersionId = useMemo(() => {
    if (availableVersions.length === 0) return "";
    if (uploadVersionId && availableVersions.some((v) => v.version_id === uploadVersionId)) {
      return uploadVersionId;
    }
    if (selectedVersionId && availableVersions.some((v) => v.version_id === selectedVersionId)) {
      return selectedVersionId;
    }
    return availableVersions[0].version_id;
  }, [availableVersions, uploadVersionId, selectedVersionId]);

  const handleRunSuccess = async (run: MonitoringRunDetail) => {
    syncRunContext({
      modelId: run.model_id,
      versionId: run.version_id,
      runId: run.run_id,
    });
    queryClient.setQueryData(queryKeys.runDetail(run.run_id), run);
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.models }),
      queryClient.invalidateQueries({ queryKey: ["runs"] }),
      queryClient.invalidateQueries({ queryKey: ["history"] }),
    ]);
    router.push(`/runs/${encodeURIComponent(run.run_id)}`);
  };

  const demoMutation = useMutation({
    retry: false,
    mutationFn: (scenarioName: string) =>
      driftLensApi.runDemoScenario({ scenario_name: scenarioName }),
    onSuccess: handleRunSuccess,
  });

  const uploadMutation = useMutation({
    retry: false,
    mutationFn: () => {
      if (!referenceFile || !currentFile || !effectiveUploadVersionId) {
        throw new Error("Missing required upload parameters.");
      }
      return driftLensApi.createUploadRun({
        versionId: effectiveUploadVersionId,
        referenceFile,
        currentFile,
        driftConfigJson,
        monitoringConfigJson,
        sliceConfigJson,
        alertConfigJson,
      });
    },
    onSuccess: handleRunSuccess,
  });

  const isRunning = demoMutation.isPending || uploadMutation.isPending;

  const scenarios = useMemo(() => demoQuery.data?.scenarios ?? [], [demoQuery.data]);

  const sortedScenarios = useMemo(() => {
    const list = [...scenarios].sort((a, b) => {
      const aFlag = FLAGSHIP_SCENARIOS.has(a.name) ? 0 : 1;
      const bFlag = FLAGSHIP_SCENARIOS.has(b.name) ? 0 : 1;
      if (aFlag !== bFlag) return aFlag - bFlag;
      return a.name.localeCompare(b.name);
    });
    if (scenarioFilter === "all") return list;
    return list.filter((s) =>
      getScenarioCategoryLabel(s).toLowerCase().includes(scenarioFilter)
    );
  }, [scenarios, scenarioFilter]);

  const activeScenarioObj: DemoScenarioInfo | undefined = useMemo(
    () => scenarios.find((s) => s.name === selectedScenario) ?? scenarios[0],
    [scenarios, selectedScenario]
  );

  const activeError =
    mode === "demo" ? demoMutation.error : uploadMutation.error;
  const classifiedError = useMemo(
    () => (activeError ? classifyRunExecutionError(activeError) : null),
    [activeError]
  );

  const handleDemoSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isRunning || !activeScenarioObj) return;
    uploadMutation.reset();
    setClientValidationError(null);
    demoMutation.mutate(activeScenarioObj.name);
  };

  const handleUploadSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isRunning) return;
    demoMutation.reset();

    if (!effectiveUploadModelId) {
      setClientValidationError("Select a registered model.");
      return;
    }
    if (!effectiveUploadVersionId) {
      setClientValidationError(
        "Select a registered model version with an associated DataContract."
      );
      return;
    }
    const fileErr = validateCombinedCsvFiles(referenceFile, currentFile);
    if (fileErr) {
      setClientValidationError(fileErr);
      return;
    }

    const jsonChecks = [
      validateOptionalJsonField(driftConfigJson, "Drift config JSON"),
      validateOptionalJsonField(
        monitoringConfigJson,
        "Monitoring config JSON"
      ),
      validateOptionalJsonField(sliceConfigJson, "Slice config JSON"),
      validateOptionalJsonField(alertConfigJson, "Alert config JSON"),
    ].filter((err): err is string => Boolean(err));

    if (jsonChecks.length > 0) {
      setClientValidationError(jsonChecks[0]);
      return;
    }

    setClientValidationError(null);
    uploadMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="New Monitoring Run"
        description="Execute a reproducible synthetic scenario or upload reference and current CSV datasets against a registered model version."
      />

      {/* Mode Switcher */}
      <div
        role="tablist"
        aria-label="Monitoring run input mode"
        className="inline-flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] p-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={mode === "demo"}
          disabled={isRunning}
          onClick={() => {
            setMode("demo");
            setClientValidationError(null);
          }}
          className={cn(
            "inline-flex items-center gap-2 rounded-md px-3.5 py-2 text-xs font-medium transition-colors",
            mode === "demo"
              ? "bg-[var(--accent-primary-muted)] text-[var(--accent-primary)] border border-[var(--accent-primary)]/30"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          )}
        >
          <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
          Synthetic Demo Lab
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === "upload"}
          disabled={isRunning}
          onClick={() => {
            setMode("upload");
            setClientValidationError(null);
          }}
          className={cn(
            "inline-flex items-center gap-2 rounded-md px-3.5 py-2 text-xs font-medium transition-colors",
            mode === "upload"
              ? "bg-[var(--accent-primary-muted)] text-[var(--accent-primary)] border border-[var(--accent-primary)]/30"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          )}
        >
          <Upload className="h-3.5 w-3.5" aria-hidden="true" />
          Upload CSV Datasets
        </button>
      </div>

      {/* Honest In-Progress Banner (Task 4) */}
      {isRunning ? (
        <div
          role="status"
          aria-live="polite"
          data-testid="run-in-progress-banner"
          className="rounded-lg border border-[var(--accent-primary)]/40 bg-[var(--accent-primary-muted)] p-4 space-y-2.5"
        >
          <div className="flex items-center gap-2.5">
            <Loader2
              className="h-4 w-4 animate-spin text-[var(--accent-primary)] shrink-0"
              aria-hidden="true"
            />
            <p className="text-xs font-semibold text-[var(--text-primary)]">
              Monitoring analysis in progress on server…
            </p>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-elevated)]">
            <div className="h-full w-2/5 rounded-full bg-[var(--accent-primary)] animate-pulse" />
          </div>
          <p className="text-xs text-[var(--text-secondary)]">
            {mode === "demo" && activeScenarioObj
              ? `Executing allowlisted synthetic scenario '${activeScenarioObj.name}' (${formatInteger(activeScenarioObj.row_count)} current rows vs reference population).`
              : `Uploading and analyzing '${referenceFile?.name ?? ""}' (${formatFileSize(referenceFile?.size ?? 0)}) and '${currentFile?.name ?? ""}' (${formatFileSize(currentFile?.size ?? 0)}).`}{" "}
            Duplicate submissions are disabled and automatic retries are turned off. Navigating away or interrupting the browser request does not guarantee server-side cancellation.
          </p>
        </div>
      ) : null}

      {/* Classified Execution Error Alert */}
      {classifiedError ? (
        <div
          role="alert"
          data-testid="run-execution-error"
          className={cn(
            "rounded-lg border p-4 space-y-2",
            classifiedError.isBlockingQualityFailure
              ? "border-[var(--status-warning)]/50 bg-[var(--status-warning-bg)]"
              : "border-[var(--status-critical)]/50 bg-[var(--status-critical-bg)]"
          )}
        >
          <div className="flex items-start gap-2.5">
            {classifiedError.isBlockingQualityFailure ? (
              <ShieldAlert
                className="h-5 w-5 shrink-0 text-[var(--status-warning)] mt-0.5"
                aria-hidden="true"
              />
            ) : (
              <AlertTriangle
                className="h-5 w-5 shrink-0 text-[var(--status-critical)] mt-0.5"
                aria-hidden="true"
              />
            )}
            <div className="space-y-1.5 min-w-0">
              <h3 className="text-xs font-semibold text-[var(--text-primary)]">
                {classifiedError.title}
              </h3>
              <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                {classifiedError.message}
              </p>
              {classifiedError.details.length > 0 ? (
                <ul className="list-disc pl-4 space-y-0.5 text-[11px] font-mono-tech text-[var(--text-primary)]">
                  {classifiedError.details.slice(0, 6).map((detail, idx) => (
                    <li key={idx}>{detail}</li>
                  ))}
                </ul>
              ) : null}
              {classifiedError.shouldCheckHistory ? (
                <p className="text-xs text-[var(--text-primary)] pt-1">
                  Before retrying, inspect{" "}
                  <Link
                    href="/history"
                    className="underline text-[var(--accent-primary)] font-medium"
                  >
                    Run History
                  </Link>{" "}
                  to verify whether the run persisted on the server.
                </p>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}

      {clientValidationError ? (
        <ErrorState
          title="Form Validation Error"
          message={clientValidationError}
        />
      ) : null}

      {/* MODE A: Synthetic Demo Lab */}
      {mode === "demo" ? (
        <form onSubmit={handleDemoSubmit} className="space-y-6">
          <SectionCard
            title="Synthetic Demo Lab"
            description="Run any allowlisted scenario from the DriftLens loan default benchmark registry. Demo execution automatically provisions demo_loan_default (v1.0.0) if not yet registered."
            actions={
              <div className="flex flex-wrap gap-1.5">
                {[
                  { id: "all", label: "All" },
                  { id: "flagship", label: "Flagship" },
                  { id: "drift", label: "Drift" },
                  { id: "slice", label: "Slice" },
                  { id: "label", label: "Label Coverage" },
                  { id: "quality", label: "Data Quality" },
                ].map((chip) => (
                  <button
                    key={chip.id}
                    type="button"
                    disabled={isRunning}
                    onClick={() => setScenarioFilter(chip.id)}
                    className={cn(
                      "rounded px-2 py-1 text-[11px] font-medium border transition-colors",
                      scenarioFilter === chip.id
                        ? "border-[var(--accent-primary)] bg-[var(--accent-primary-muted)] text-[var(--accent-primary)]"
                        : "border-[var(--border-subtle)] bg-[var(--bg-app)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    )}
                  >
                    {chip.label}
                  </button>
                ))}
              </div>
            }
          >
            {demoQuery.isLoading ? (
              <LoadingSkeleton rows={6} />
            ) : demoQuery.isError ? (
              <ErrorState
                title="Could not load synthetic scenarios"
                message={
                  demoQuery.error instanceof Error
                    ? demoQuery.error.message
                    : "Backend demo registry request failed."
                }
                onRetry={() => void demoQuery.refetch()}
              />
            ) : (
              <div className="space-y-4">
                <div
                  role="radiogroup"
                  aria-label="Synthetic monitoring scenarios"
                  className="grid gap-3 md:grid-cols-2"
                >
                  {sortedScenarios.map((scenario) => {
                    const isFlagship = FLAGSHIP_SCENARIOS.has(scenario.name);
                    const isSelected =
                      activeScenarioObj?.name === scenario.name;
                    const category = getScenarioCategoryLabel(scenario);

                    return (
                      <label
                        key={scenario.name}
                        data-testid={`scenario-card-${scenario.name}`}
                        className={cn(
                          "cursor-pointer rounded-md border p-3.5 transition-colors flex flex-col justify-between gap-2",
                          isSelected
                            ? "border-[var(--accent-primary)] bg-[var(--accent-primary-muted)]/60"
                            : "border-[var(--border-subtle)] bg-[var(--bg-app)] hover:border-[var(--border-strong)]",
                          isRunning && "opacity-60 pointer-events-none"
                        )}
                      >
                        <div className="space-y-1.5">
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex items-center gap-2 min-w-0">
                              <input
                                type="radio"
                                name="demo-scenario"
                                value={scenario.name}
                                checked={isSelected}
                                disabled={isRunning}
                                onChange={() => setSelectedScenario(scenario.name)}
                                className="accent-[var(--accent-primary)]"
                              />
                              <span className="text-xs font-semibold font-mono-tech text-[var(--text-primary)] truncate">
                                {scenario.name}
                              </span>
                            </div>
                            <span
                              className={cn(
                                "shrink-0 inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium border",
                                isFlagship
                                  ? "border-[var(--accent-primary)]/40 bg-[var(--accent-primary-muted)] text-[var(--accent-primary)]"
                                  : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)]"
                              )}
                            >
                              {isFlagship ? (
                                <Sparkles
                                  className="h-2.5 w-2.5"
                                  aria-hidden="true"
                                />
                              ) : null}
                              {category}
                            </span>
                          </div>
                          <p className="text-xs text-[var(--text-secondary)] leading-relaxed pl-6">
                            {scenario.description}
                          </p>
                        </div>

                        <div className="flex items-center justify-between pl-6 pt-1 text-[11px] font-mono-tech text-[var(--text-muted)]">
                          <span>Rows: {formatInteger(scenario.row_count)}</span>
                          <span>
                            {scenario.is_synthetic ? "Synthetic CSV" : "Dataset"}
                          </span>
                        </div>
                      </label>
                    );
                  })}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-subtle)] pt-4">
                  <div className="text-xs text-[var(--text-secondary)]">
                    Selected:{" "}
                    <span className="font-mono-tech font-medium text-[var(--text-primary)]">
                      {activeScenarioObj?.name ?? "None"}
                    </span>
                    <span className="block text-[11px] text-[var(--text-muted)] mt-0.5">
                      Runs synchronously against persisted DuckDB storage. Critical analytical findings still return HTTP 201 and open the report workspace.
                    </span>
                  </div>
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={isRunning || !activeScenarioObj}
                  >
                    {demoMutation.isPending ? (
                      <>
                        <Loader2
                          className="h-3.5 w-3.5 mr-1.5 animate-spin"
                          aria-hidden="true"
                        />
                        Executing Demo…
                      </>
                    ) : (
                      <>
                        <Play className="h-3.5 w-3.5 mr-1.5" aria-hidden="true" />
                        Run Demo Scenario
                      </>
                    )}
                  </Button>
                </div>
              </div>
            )}
          </SectionCard>
        </form>
      ) : (
        /* MODE B: CSV Upload */
        <form onSubmit={handleUploadSubmit} className="space-y-6">
          <SectionCard
            title="Upload Reference & Current Datasets"
            description="Submit CSV files against a registered model version DataContract. Validation runs server-side; blocking data quality errors halt monitoring with HTTP 422."
          >
            {isLoadingModels ? (
              <LoadingSkeleton rows={4} />
            ) : models.length === 0 ? (
              <EmptyState
                icon={<Database className="h-5 w-5" aria-hidden="true" />}
                title="Register a model and DataContract first"
                description="Custom CSV monitoring requires a registered model version defining feature roles, labels, and monitoring mode."
                actions={
                  <Link href="/models">
                    <Button variant="primary" size="sm">
                      Go to Model Registry
                    </Button>
                  </Link>
                }
              />
            ) : (
              <div className="space-y-5">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="upload-model-select"
                      className="block text-xs font-medium text-[var(--text-primary)] mb-1.5"
                    >
                      Target Model *
                    </label>
                    <select
                      id="upload-model-select"
                      disabled={isRunning}
                      value={effectiveUploadModelId}
                      onChange={(e) => {
                        setUploadModelId(e.target.value);
                        setUploadVersionId("");
                      }}
                      className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 text-xs text-[var(--text-primary)] font-mono-tech"
                    >
                      {models.map((m) => (
                        <option key={m.model_id} value={m.model_id}>
                          {m.name} ({m.model_id})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="upload-version-select"
                      className="block text-xs font-medium text-[var(--text-primary)] mb-1.5"
                    >
                      Target Version *
                    </label>
                    <select
                      id="upload-version-select"
                      disabled={
                        isRunning ||
                        modelDetailQuery.isLoading ||
                        availableVersions.length === 0
                      }
                      value={effectiveUploadVersionId}
                      onChange={(e) => setUploadVersionId(e.target.value)}
                      className="h-9 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 text-xs text-[var(--text-primary)] font-mono-tech"
                    >
                      {availableVersions.length === 0 ? (
                        <option value="">
                          No registered versions for this model
                        </option>
                      ) : (
                        availableVersions.map((v) => (
                          <option key={v.version_id} value={v.version_id}>
                            v{v.version} ({v.data_contract.monitoring_mode})
                          </option>
                        ))
                      )}
                    </select>
                    {effectiveUploadModelId &&
                    !modelDetailQuery.isLoading &&
                    availableVersions.length === 0 ? (
                      <p className="text-[11px] text-[var(--status-warning)] mt-1">
                        Register a version in{" "}
                        <Link href="/models" className="underline">
                          Model Registry
                        </Link>{" "}
                        before uploading CSVs.
                      </p>
                    ) : null}
                  </div>
                </div>

                <div className="grid gap-4 lg:grid-cols-2">
                  <CsvDropzone
                    label="Reference Dataset (.csv) *"
                    description="Baseline reference distribution for statistical drift, performance comparison, and reference quantile bins."
                    file={referenceFile}
                    disabled={isRunning}
                    onSelect={(f) => {
                      setReferenceFile(f);
                      setClientValidationError(null);
                    }}
                  />
                  <CsvDropzone
                    label="Current Dataset (.csv) *"
                    description="Production / evaluation batch to analyze against the reference baseline and DataContract."
                    file={currentFile}
                    disabled={isRunning}
                    onSelect={(f) => {
                      setCurrentFile(f);
                      setClientValidationError(null);
                    }}
                  />
                </div>

                <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/40 px-3 py-2 text-[11px] text-[var(--text-secondary)] flex flex-wrap items-center justify-between gap-2">
                  <span>
                    Documented server upload defaults:{" "}
                    <span className="font-mono-tech text-[var(--text-primary)]">
                      {formatFileSize(BACKEND_UPLOAD_DEFAULTS.maxFileSizeBytes)}
                    </span>{" "}
                    per file ·{" "}
                    <span className="font-mono-tech text-[var(--text-primary)]">
                      {formatFileSize(
                        BACKEND_UPLOAD_DEFAULTS.maxCombinedUploadBytes
                      )}
                    </span>{" "}
                    combined ·{" "}
                    <span className="font-mono-tech text-[var(--text-primary)]">
                      {formatInteger(BACKEND_UPLOAD_DEFAULTS.maxRows)}
                    </span>{" "}
                    max rows (server-side limits remain authoritative).
                  </span>
                  {referenceFile && currentFile ? (
                    <span className="font-mono-tech text-[var(--text-primary)]">
                      Combined:{" "}
                      {formatFileSize(referenceFile.size + currentFile.size)}
                    </span>
                  ) : null}
                </div>

                <details className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] p-3">
                  <summary className="cursor-pointer text-xs font-medium text-[var(--text-primary)]">
                    Advanced Monitoring Configuration JSON (optional)
                  </summary>
                  <p className="text-[11px] text-[var(--text-secondary)] mt-1 mb-3">
                    Leave blank to use validated backend defaults, or pass JSON objects matching DriftConfig, ModelMonitoringConfig, SliceConfig, or AlertConfig.
                  </p>
                  <div className="grid gap-3 md:grid-cols-2">
                    {[
                      {
                        id: "cfg-drift",
                        label: "drift_config_json",
                        value: driftConfigJson,
                        setter: setDriftConfigJson,
                        placeholder: '{"alpha": 0.05}',
                      },
                      {
                        id: "cfg-monitoring",
                        label: "monitoring_config_json",
                        value: monitoringConfigJson,
                        setter: setMonitoringConfigJson,
                        placeholder: '{"high_confidence_threshold": 0.9}',
                      },
                      {
                        id: "cfg-slice",
                        label: "slice_config_json",
                        value: sliceConfigJson,
                        setter: setSliceConfigJson,
                        placeholder: '{"min_slice_records": 50}',
                      },
                      {
                        id: "cfg-alert",
                        label: "alert_config_json",
                        value: alertConfigJson,
                        setter: setAlertConfigJson,
                        placeholder: '{"accuracy_drop_warning": 0.05}',
                      },
                    ].map((cfg) => (
                      <div key={cfg.id}>
                        <label
                          htmlFor={cfg.id}
                          className="block text-[11px] font-mono-tech text-[var(--text-secondary)] mb-1"
                        >
                          {cfg.label}
                        </label>
                        <textarea
                          id={cfg.id}
                          rows={2}
                          disabled={isRunning}
                          value={cfg.value}
                          onChange={(e) => cfg.setter(e.target.value)}
                          placeholder={cfg.placeholder}
                          className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)] p-2 text-xs font-mono-tech text-[var(--text-primary)]"
                        />
                      </div>
                    ))}
                  </div>
                </details>

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-subtle)] pt-4">
                  <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                    <CheckCircle2
                      className="h-4 w-4 text-[var(--accent-primary)] shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      Stateless temporary server staging; raw CSVs are deleted after analysis.
                    </span>
                  </div>
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={
                      isRunning ||
                      !effectiveUploadVersionId ||
                      !referenceFile ||
                      !currentFile
                    }
                  >
                    {uploadMutation.isPending ? (
                      <>
                        <Loader2
                          className="h-3.5 w-3.5 mr-1.5 animate-spin"
                          aria-hidden="true"
                        />
                        Executing Monitoring Run…
                      </>
                    ) : (
                      <>
                        <Play className="h-3.5 w-3.5 mr-1.5" aria-hidden="true" />
                        Execute Monitoring Run
                      </>
                    )}
                  </Button>
                </div>
              </div>
            )}
          </SectionCard>
        </form>
      )}
    </div>
  );
}
