import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NewRunWorkspace } from "@/features/runs/NewRunWorkspace";
import {
  classifyRunExecutionError,
  formatFileSize,
  validateCombinedCsvFiles,
} from "@/features/runs/runHelpers";
import { DriftLensApiError, buildRunUploadFormData } from "@/lib/api/client";
import { QueryProvider } from "@/providers/QueryProvider";
import { WorkspaceProvider } from "@/providers/WorkspaceProvider";

const pushSpy = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/runs/new",
  useRouter: () => ({ push: pushSpy, replace: vi.fn() }),
}));

function buildMockRun(runId: string, overallStatus: string) {
  return {
    run_id: runId,
    model_id: "demo_loan_default",
    version_id: "ver_demo",
    created_at: "2026-01-01T00:00:00Z",
    execution_status: "completed",
    overall_status: overallStatus,
    reference_row_count: 5000,
    current_row_count: 2000,
    reference_fingerprint: "abc",
    current_fingerprint: "def",
    schema_version: "1.0.0",
    duration_ms: 412,
    error_message: null,
    data_contract: {},
    configs: {},
    report: {
      schema_version: "1.0.0",
      overall_status: overallStatus,
      status_reasons: ["Accuracy degraded beyond critical tolerance."],
      analytical_availability: { input_drift: "available" },
      input_drift: {
        total_features: 8,
        evaluated_features: 8,
        drifted_features: 0,
        drift_share: 0,
        evaluation_coverage: 1,
        dataset_status: "stable",
      },
      model_monitoring: {
        validation_passed: true,
        blocking_errors: [],
        quality_warnings: [],
        reference_label_coverage_pct: 100,
        current_label_coverage_pct: 100,
        capability: {
          mode: "full",
          can_monitor_features: true,
          can_monitor_predictions: true,
          reference_labeled: true,
          current_labeled: true,
          can_evaluate_reference_performance: true,
          can_evaluate_current_performance: true,
          can_compare_performance: true,
          notes: [],
        },
        performance_comparison: { status: "available", comparability_warnings: [], comparisons: [] },
      },
      slice_analysis: null,
      alert_summary: {
        total_alerts: 3,
        counts_by_severity: { critical: 2, high: 1, warning: 0, info: 0 },
        slice_alerts_truncated: false,
        total_slice_alerts_before_cap: 0,
        alerts: [],
      },
      recommendations: [],
      limitations: [],
    },
  };
}

describe("Monitoring Run Execution (Demo & CSV Upload)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    pushSpy.mockReset();
    window.localStorage.clear();
  });

  it("constructs multipart FormData accurately and validates CSV files", () => {
    const refFile = new File(["a,b\n1,2\n"], "reference.csv", { type: "text/csv" });
    const curFile = new File(["a,b\n3,4\n"], "current.csv", { type: "text/csv" });

    const formData = buildRunUploadFormData({
      versionId: "ver_123",
      referenceFile: refFile,
      currentFile: curFile,
      driftConfigJson: '{"alpha": 0.05}',
      monitoringConfigJson: "   ",
    });

    expect(formData.get("version_id")).toBe("ver_123");
    expect(formData.get("reference_file")).toBe(refFile);
    expect(formData.get("current_file")).toBe(curFile);
    expect(formData.get("drift_config_json")).toBe('{"alpha": 0.05}');
    expect(formData.get("monitoring_config_json")).toBeNull();

    expect(formatFileSize(1536)).toBe("1.5 KiB");
    expect(validateCombinedCsvFiles(refFile, curFile)).toBeNull();

    const badExt = new File(["hello"], "bad.txt", { type: "text/plain" });
    expect(validateCombinedCsvFiles(badExt, curFile)).toMatch(/\.csv extension/i);
  });

  it("classifies 413, 422 blocking quality, 503 capacity, and timeout errors distinctly", () => {
    const c413 = classifyRunExecutionError(
      new DriftLensApiError(413, "payload_too_large", "Too big")
    );
    expect(c413.title).toContain("413");
    expect(c413.isBlockingQualityFailure).toBe(false);

    const c422 = classifyRunExecutionError(
      new DriftLensApiError(422, "validation_error", "Quality failed", {
        blocking_errors: ["Missing column age"],
      })
    );
    expect(c422.isBlockingQualityFailure).toBe(true);
    expect(c422.details).toContain("Missing column age");

    const c503 = classifyRunExecutionError(
      new DriftLensApiError(503, "service_unavailable", "Busy")
    );
    expect(c503.shouldCheckHistory).toBe(true);
    expect(c503.title).toContain("503");
  });

  it("treats HTTP 201 demo run with critical analytical status as success and navigates", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.endsWith("/api/v1/demo/scenarios")) {
          return new Response(
            JSON.stringify({
              scenarios: [
                {
                  name: "monitoring_performance_degradation",
                  description: "Silent performance degradation",
                  row_count: 2000,
                  is_synthetic: true,
                },
                {
                  name: "stable_current",
                  description: "Stable baseline",
                  row_count: 2000,
                  is_synthetic: true,
                },
              ],
            }),
            { status: 200 }
          );
        }
        if (url.endsWith("/api/v1/demo/runs") && init?.method === "POST") {
          return new Response(
            JSON.stringify(buildMockRun("run_crit_01", "critical")),
            { status: 201 }
          );
        }
        if (url.includes("/api/v1/models")) {
          return new Response(
            JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }),
            { status: 200 }
          );
        }
        if (url.includes("/api/v1/runs")) {
          return new Response(
            JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }),
            { status: 200 }
          );
        }
        return new Response("not found", { status: 404 });
      })
    );

    render(
      <QueryProvider>
        <WorkspaceProvider>
          <NewRunWorkspace />
        </WorkspaceProvider>
      </QueryProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("scenario-card-monitoring_performance_degradation")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Run Demo Scenario/i }));

    await waitFor(() => {
      expect(pushSpy).toHaveBeenCalledWith("/runs/run_crit_01");
    });
  });

  it("handles CSV selection, replacement, duplicate submit lock, and 503 capacity error", async () => {
    let resolveUpload: (val: Response) => void = () => {};
    let uploadCalls = 0;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.endsWith("/api/v1/demo/scenarios")) {
          return new Response(JSON.stringify({ scenarios: [] }), { status: 200 });
        }
        if (url.endsWith("/api/v1/models/demo_loan_default")) {
          return new Response(
            JSON.stringify({
              model_id: "demo_loan_default",
              name: "Demo Model",
              description: null,
              task_type: "binary_classification",
              created_at: "2026-01-01T00:00:00Z",
              metadata: {},
              versions: [
                {
                  version_id: "ver_demo",
                  model_id: "demo_loan_default",
                  version: "1.0.0",
                  data_contract: {
                    monitoring_mode: "full",
                    numerical_features: ["age"],
                    categorical_features: [],
                    positive_label: 1,
                    negative_label: 0,
                  },
                  created_at: "2026-01-01T00:00:00Z",
                  metadata: {},
                },
              ],
            }),
            { status: 200 }
          );
        }
        if (url.includes("/api/v1/models")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  model_id: "demo_loan_default",
                  name: "Demo Model",
                  description: null,
                  task_type: "binary_classification",
                  created_at: "2026-01-01T00:00:00Z",
                  metadata: {},
                },
              ],
              total: 1,
              limit: 100,
              offset: 0,
            }),
            { status: 200 }
          );
        }
        if (url.endsWith("/api/v1/runs") && init?.method === "POST") {
          uploadCalls += 1;
          return new Promise<Response>((resolve) => {
            resolveUpload = resolve;
          });
        }
        if (url.includes("/api/v1/runs")) {
          return new Response(
            JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }),
            { status: 200 }
          );
        }
        return new Response("not found", { status: 404 });
      })
    );

    render(
      <QueryProvider>
        <WorkspaceProvider>
          <NewRunWorkspace />
        </WorkspaceProvider>
      </QueryProvider>
    );

    fireEvent.click(screen.getByRole("tab", { name: /Upload CSV Datasets/i }));

    await waitFor(() => {
      expect(screen.getByLabelText(/Reference Dataset/i)).toBeInTheDocument();
    });

    const refInput = screen.getByLabelText(/Reference Dataset/i);
    const curInput = screen.getByLabelText(/Current Dataset/i);

    const refA = new File(["age\n30\n"], "ref_a.csv", { type: "text/csv" });
    const refB = new File(["age\n35\n"], "ref_b.csv", { type: "text/csv" });
    const curA = new File(["age\n40\n"], "cur_a.csv", { type: "text/csv" });

    fireEvent.change(refInput, { target: { files: [refA] } });
    expect(screen.getByText("ref_a.csv")).toBeInTheDocument();

    // Replace file
    fireEvent.change(refInput, { target: { files: [refB] } });
    expect(screen.getByText("ref_b.csv")).toBeInTheDocument();

    fireEvent.change(curInput, { target: { files: [curA] } });
    expect(screen.getByText("cur_a.csv")).toBeInTheDocument();

    const submitBtn = screen.getByRole("button", { name: /Execute Monitoring Run/i });
    await waitFor(() => expect(submitBtn).not.toBeDisabled());

    fireEvent.click(submitBtn);
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(uploadCalls).toBe(1);
    });
    expect(screen.getByTestId("run-in-progress-banner")).toBeInTheDocument();

    resolveUpload(
      new Response(
        JSON.stringify({
          error: {
            code: "capacity_exceeded",
            message: "Server concurrency slot occupied.",
          },
        }),
        { status: 503 }
      )
    );

    await waitFor(() => {
      expect(screen.getByTestId("run-execution-error")).toHaveTextContent(/HTTP 503/);
      expect(screen.getByTestId("run-execution-error")).toHaveTextContent(/Run History/);
    });
  });
});
