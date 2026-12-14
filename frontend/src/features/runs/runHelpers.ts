import { BACKEND_UPLOAD_DEFAULTS, DriftLensApiError } from "@/lib/api/client";
import type { DemoScenarioInfo } from "@/lib/schemas/api";

export const FLAGSHIP_SCENARIOS = new Set<string>([
  "monitoring_performance_degradation",
  "slice_hidden_failure",
]);

export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`;
}

export function validateCsvFileSelection(
  file: File | null,
  label: "Reference" | "Current"
): string | null {
  if (!file) {
    return `${label} CSV dataset is required.`;
  }
  if (!file.name.toLowerCase().endsWith(".csv")) {
    return `${label} file '${file.name}' must have a .csv extension.`;
  }
  if (file.size === 0) {
    return `${label} file '${file.name}' is empty (0 bytes).`;
  }
  if (file.size > BACKEND_UPLOAD_DEFAULTS.maxFileSizeBytes) {
    return `${label} file exceeds the default per-file upload limit (${formatFileSize(BACKEND_UPLOAD_DEFAULTS.maxFileSizeBytes)}).`;
  }
  return null;
}

export function validateCombinedCsvFiles(
  refFile: File | null,
  curFile: File | null
): string | null {
  const refErr = validateCsvFileSelection(refFile, "Reference");
  if (refErr) return refErr;
  const curErr = validateCsvFileSelection(curFile, "Current");
  if (curErr) return curErr;
  if (refFile && curFile) {
    const combined = refFile.size + curFile.size;
    if (combined > BACKEND_UPLOAD_DEFAULTS.maxCombinedUploadBytes) {
      return `Combined upload size (${formatFileSize(combined)}) exceeds the default limit (${formatFileSize(BACKEND_UPLOAD_DEFAULTS.maxCombinedUploadBytes)}).`;
    }
  }
  return null;
}

export function validateOptionalJsonField(raw: string, fieldLabel: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  try {
    const parsed = JSON.parse(trimmed);
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      return `${fieldLabel} must be a JSON object.`;
    }
    return null;
  } catch (err) {
    return `${fieldLabel} invalid JSON: ${err instanceof Error ? err.message : "parse error"}`;
  }
}

export interface ClassifiedRunError {
  title: string;
  message: string;
  isBlockingQualityFailure: boolean;
  shouldCheckHistory: boolean;
  details: string[];
}

export function classifyRunExecutionError(err: unknown): ClassifiedRunError {
  if (!(err instanceof DriftLensApiError)) {
    return {
      title: "Unexpected execution error",
      message: err instanceof Error ? err.message : "Failed to execute monitoring run.",
      isBlockingQualityFailure: false,
      shouldCheckHistory: true,
      details: [],
    };
  }

  const detailList: string[] = [];
  if (Array.isArray(err.details)) {
    for (const item of err.details) {
      if (typeof item === "string") {
        detailList.push(item);
      } else if (item && typeof item === "object") {
        const maybeMsg = (item as Record<string, unknown>).msg ?? JSON.stringify(item);
        detailList.push(String(maybeMsg));
      }
    }
  } else if (err.details && typeof err.details === "object") {
    const record = err.details as Record<string, unknown>;
    if (Array.isArray(record.blocking_errors)) {
      for (const b of record.blocking_errors) {
        detailList.push(String(b));
      }
    }
  }

  if (err.status === 413) {
    return {
      title: "Upload exceeds server size limits (HTTP 413)",
      message: err.message,
      isBlockingQualityFailure: false,
      shouldCheckHistory: false,
      details: detailList,
    };
  }

  if (err.status === 422) {
    return {
      title: "Blocking Input / Data Quality Validation Failure (HTTP 422)",
      message:
        err.message +
        " Monitoring was halted because input data violated blocking contract or quality checks (distinct from analytical model degradation).",
      isBlockingQualityFailure: true,
      shouldCheckHistory: false,
      details: detailList,
    };
  }

  if (err.status === 503) {
    return {
      title: "Monitoring Capacity or Database Unavailable (HTTP 503)",
      message:
        err.message +
        " The backend enforces a bounded concurrency limit (default 1 active run). Wait briefly before submitting again.",
      isBlockingQualityFailure: false,
      shouldCheckHistory: true,
      details: detailList,
    };
  }

  if (err.status === 0) {
    return {
      title: "Network or Request Timeout Failure",
      message:
        err.message +
        " Note: interrupting or timing out the client request does not automatically stop server-side analysis once accepted.",
      isBlockingQualityFailure: false,
      shouldCheckHistory: true,
      details: detailList,
    };
  }

  return {
    title: `Execution failed (HTTP ${err.status})`,
    message: err.message,
    isBlockingQualityFailure: false,
    shouldCheckHistory: err.status >= 500,
    details: detailList,
  };
}

export function getScenarioCategoryLabel(scenario: DemoScenarioInfo): string {
  const n = scenario.name.toLowerCase();
  if (FLAGSHIP_SCENARIOS.has(scenario.name)) return "Flagship Benchmark";
  if (n.includes("quality") || n.includes("invalid")) return "Data Quality";
  if (n.includes("unlabeled") || n.includes("partial")) return "Label Coverage";
  if (n.includes("calibration") || n.includes("silent")) return "Calibration / Failure";
  if (n.includes("slice")) return "Slice Behavior";
  if (n.includes("drift")) return "Data / Output Drift";
  if (n.includes("stable")) return "Baseline / Stable";
  return "Synthetic Scenario";
}
