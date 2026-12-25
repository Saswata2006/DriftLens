import { z } from "zod";
import {
  apiErrorEnvelopeSchema,
  demoScenariosResponseSchema,
  healthResponseSchema,
  modelDetailResponseSchema,
  modelHistoryResponseSchema,
  modelListResponseSchema,
  modelResponseSchema,
  modelVersionResponseSchema,
  monitoringRunDetailSchema,
  monitoringRunListResponseSchema,
  operationalMetricsSchema,
  readinessResponseSchema,
  type DemoRunRequest,
  type DemoScenariosResponse,
  type HealthResponse,
  type ModelCreateRequest,
  type ModelDetailResponse,
  type ModelHistoryResponse,
  type ModelListResponse,
  type ModelResponse,
  type ModelVersionCreateRequest,
  type ModelVersionResponse,
  type MonitoringRunDetail,
  type MonitoringRunListResponse,
  type OperationalMetrics,
  type ReadinessResponse,
} from "@/lib/schemas/api";

/**
 * Documented backend upload defaults from `backend/app/core/config.py`.
 * Server-side enforcement remains authoritative.
 */
export const BACKEND_UPLOAD_DEFAULTS = {
  maxFileSizeBytes: 25 * 1024 * 1024, // 25 MiB per file
  maxCombinedUploadBytes: 50 * 1024 * 1024, // 50 MiB combined
  maxRows: 250_000,
} as const;

export class DriftLensApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "DriftLensApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
}

function defaultMessageForStatus(status: number): { code: string; message: string } {
  switch (status) {
    case 404:
      return { code: "not_found", message: "The requested resource was not found." };
    case 409:
      return { code: "conflict", message: "Resource conflict detected." };
    case 413:
      return { code: "payload_too_large", message: "Uploaded payload exceeds size limits." };
    case 422:
      return { code: "validation_error", message: "Input or data quality validation failed." };
    case 503:
      return {
        code: "service_unavailable",
        message: "Backend capacity or database is currently unavailable.",
      };
    default:
      return { code: "api_error", message: `Backend request failed (HTTP ${status}).` };
  }
}

export async function parseApiError(response: Response): Promise<DriftLensApiError> {
  const fallback = defaultMessageForStatus(response.status);
  try {
    const raw = await response.json();
    const parsed = apiErrorEnvelopeSchema.safeParse(raw);
    if (parsed.success) {
      return new DriftLensApiError(
        response.status,
        parsed.data.error.code,
        parsed.data.error.message,
        parsed.data.error.details
      );
    }
    return new DriftLensApiError(response.status, fallback.code, fallback.message, raw);
  } catch {
    return new DriftLensApiError(response.status, fallback.code, fallback.message);
  }
}

export async function apiFetch<T>(
  path: string,
  schema: z.ZodType<T>,
  options: RequestInit = {}
): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  let response: Response;
  try {
    const method = (options.method ?? "GET").toUpperCase();
    let csrfToken: string | undefined;
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      const sessionResponse = await fetch(`${getApiBaseUrl()}/auth/session`, {
        credentials: "include",
        cache: "no-store",
      });
      if (!sessionResponse.ok) {
        throw new DriftLensApiError(401, "unauthorized", "Authentication required.");
      }
      const session = (await sessionResponse.json()) as { csrf_token: string };
      csrfToken = session.csrf_token;
    }
    response = await fetch(url, {
      ...options,
      credentials: "include",
      headers: {
        Accept: "application/json",
        ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
        ...options.headers,
      },
    });
  } catch (err) {
    if (err instanceof DriftLensApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new DriftLensApiError(
        0,
        "request_aborted",
        "Request was cancelled or timed out. Check Run History before retrying."
      );
    }
    throw new DriftLensApiError(
      0,
      "network_error",
      "Unable to reach DriftLens API. Verify the backend server is running."
    );
  }

  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined") {
      window.location.replace("/login");
    }
    throw await parseApiError(response);
  }

  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new DriftLensApiError(
      response.status,
      "invalid_json",
      "Backend returned malformed JSON."
    );
  }

  const validated = schema.safeParse(data);
  if (!validated.success) {
    throw new DriftLensApiError(
      response.status,
      "schema_mismatch",
      "Backend response did not match expected API contract.",
      validated.error.issues
    );
  }

  return validated.data;
}

export interface UploadRunParams {
  versionId: string;
  referenceFile: File;
  currentFile: File;
  driftConfigJson?: string;
  monitoringConfigJson?: string;
  sliceConfigJson?: string;
  alertConfigJson?: string;
}

export function buildRunUploadFormData(params: UploadRunParams): FormData {
  const form = new FormData();
  form.append("version_id", params.versionId);
  form.append("reference_file", params.referenceFile);
  form.append("current_file", params.currentFile);
  if (params.driftConfigJson?.trim()) {
    form.append("drift_config_json", params.driftConfigJson.trim());
  }
  if (params.monitoringConfigJson?.trim()) {
    form.append("monitoring_config_json", params.monitoringConfigJson.trim());
  }
  if (params.sliceConfigJson?.trim()) {
    form.append("slice_config_json", params.sliceConfigJson.trim());
  }
  if (params.alertConfigJson?.trim()) {
    form.append("alert_config_json", params.alertConfigJson.trim());
  }
  return form;
}

export const driftLensApi = {
  getHealth: (signal?: AbortSignal): Promise<HealthResponse> =>
    apiFetch("/health", healthResponseSchema, { signal }),

  getReadiness: (signal?: AbortSignal): Promise<ReadinessResponse> =>
    apiFetch("/ready", readinessResponseSchema, { signal }),

  getOperationalMetrics: (signal?: AbortSignal): Promise<OperationalMetrics> =>
    apiFetch("/api/v1/ops/metrics", operationalMetricsSchema, { signal }),

  listModels: (signal?: AbortSignal): Promise<ModelListResponse> =>
    apiFetch(
      "/api/v1/models?limit=100&offset=0&sort_by=created_at&sort_order=desc",
      modelListResponseSchema,
      { signal }
    ),

  getModel: (modelId: string, signal?: AbortSignal): Promise<ModelDetailResponse> =>
    apiFetch(`/api/v1/models/${encodeURIComponent(modelId)}`, modelDetailResponseSchema, {
      signal,
    }),

  registerModel: (payload: ModelCreateRequest): Promise<ModelResponse> =>
    apiFetch("/api/v1/models", modelResponseSchema, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  registerModelVersion: (
    modelId: string,
    payload: ModelVersionCreateRequest
  ): Promise<ModelVersionResponse> =>
    apiFetch(
      `/api/v1/models/${encodeURIComponent(modelId)}/versions`,
      modelVersionResponseSchema,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  listRuns: (
    params: {
      modelId?: string | null;
      versionId?: string | null;
      limit?: number;
      offset?: number;
      sortBy?: "created_at" | "overall_status" | "duration_ms" | "run_id";
      sortOrder?: "asc" | "desc";
    } = {},
    signal?: AbortSignal
  ): Promise<MonitoringRunListResponse> => {
    const search = new URLSearchParams();
    search.set("limit", String(params.limit ?? 50));
    search.set("offset", String(params.offset ?? 0));
    if (params.sortBy) search.set("sort_by", params.sortBy);
    if (params.sortOrder) search.set("sort_order", params.sortOrder);
    if (params.modelId) search.set("model_id", params.modelId);
    if (params.versionId) search.set("version_id", params.versionId);
    return apiFetch(`/api/v1/runs?${search.toString()}`, monitoringRunListResponseSchema, {
      signal,
    });
  },

  getModelHistory: (
    params: {
      modelId: string;
      versionId?: string | null;
      limit?: number;
      offset?: number;
      sortOrder?: "asc" | "desc";
    },
    signal?: AbortSignal
  ): Promise<ModelHistoryResponse> => {
    const search = new URLSearchParams();
    search.set("limit", String(params.limit ?? 50));
    search.set("offset", String(params.offset ?? 0));
    search.set("sort_order", params.sortOrder ?? "asc");
    if (params.versionId) search.set("version_id", params.versionId);
    return apiFetch(
      `/api/v1/models/${encodeURIComponent(params.modelId)}/history?${search.toString()}`,
      modelHistoryResponseSchema,
      { signal }
    );
  },

  getRun: (runId: string, signal?: AbortSignal): Promise<MonitoringRunDetail> =>
    apiFetch(`/api/v1/runs/${encodeURIComponent(runId)}`, monitoringRunDetailSchema, {
      signal,
    }),

  listDemoScenarios: (signal?: AbortSignal): Promise<DemoScenariosResponse> =>
    apiFetch("/api/v1/demo/scenarios", demoScenariosResponseSchema, { signal }),

  runDemoScenario: (
    payload: DemoRunRequest,
    signal?: AbortSignal
  ): Promise<MonitoringRunDetail> =>
    apiFetch("/api/v1/demo/runs", monitoringRunDetailSchema, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    }),

  createUploadRun: (
    params: UploadRunParams,
    signal?: AbortSignal
  ): Promise<MonitoringRunDetail> =>
    apiFetch("/api/v1/runs", monitoringRunDetailSchema, {
      method: "POST",
      body: buildRunUploadFormData(params),
      signal,
    }),
};
