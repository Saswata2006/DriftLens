import React, { useRef, useState } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/layout/AppShell";
import { MobileDrawer } from "@/components/layout/MobileDrawer";
import { SilentFailureInspectorView } from "@/features/failures/SilentFailureInspectorView";
import { ModelRegistryView } from "@/features/models/ModelRegistryView";
import { NewRunWorkspace } from "@/features/runs/NewRunWorkspace";
import { classifyRunExecutionError } from "@/features/runs/runHelpers";
import { DriftLensApiError } from "@/lib/api/client";
import { QueryProvider } from "@/providers/QueryProvider";
import { ThemeProvider } from "@/providers/ThemeProvider";
import { WorkspaceProvider } from "@/providers/WorkspaceProvider";

function renderWithWorkspace(ui: React.ReactNode) {
  return render(
    <ThemeProvider>
      <QueryProvider>
        <WorkspaceProvider>{ui}</WorkspaceProvider>
      </QueryProvider>
    </ThemeProvider>
  );
}

function DrawerFocusHarness() {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  return (
    <div>
      <button ref={triggerRef} type="button" onClick={() => setOpen(true)}>
        Open Drawer Trigger
      </button>
      <MobileDrawer open={open} onClose={() => setOpen(false)} />
    </div>
  );
}

function buildCustomThresholdRun(runId: string, threshold: number) {
  return {
    run_id: runId,
    model_id: "loan_default",
    version_id: "ver_1",
    created_at: "2026-01-01T00:00:00Z",
    execution_status: "completed",
    overall_status: "warning",
    reference_row_count: 5000,
    current_row_count: 2000,
    reference_fingerprint: "ref_fp",
    current_fingerprint: "cur_fp",
    schema_version: "1.0.0",
    duration_ms: 210,
    error_message: null,
    data_contract: {},
    configs: {},
    report: {
      schema_version: "1.0.0",
      overall_status: "warning",
      status_reasons: ["Custom threshold silent failure check"],
      analytical_availability: { silent_failures: "available" },
      input_drift: null,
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
        current_silent_failures: {
          status: "available",
          confidence_threshold: threshold,
          total_records: 2000,
          labeled_eligible_records: 2000,
          high_confidence_labeled_records: 320,
          high_confidence_incorrect_count: 42,
          overall_error_rate: 0.25,
          high_confidence_error_rate: 42 / 320,
          high_confidence_coverage: 320 / 2000,
          silent_failure_rate: 42 / 2000,
          false_positive_count: 10,
          false_negative_count: 32,
          top_failures: [
            {
              row_index: 19,
              predicted_label: 0,
              actual_label: 1,
              probability: 0.11,
              confidence: 0.89,
              error_type: "false_negative",
            },
          ],
          failure_records_truncated: true,
          omitted_failure_record_count: 41,
          warnings: [],
        },
        reference_silent_failures: {
          status: "available",
          confidence_threshold: threshold,
          total_records: 5000,
          labeled_eligible_records: 5000,
          high_confidence_labeled_records: 800,
          high_confidence_incorrect_count: 30,
          overall_error_rate: 0.2,
          high_confidence_error_rate: 30 / 800,
          high_confidence_coverage: 800 / 5000,
          silent_failure_rate: 30 / 5000,
          false_positive_count: 12,
          false_negative_count: 18,
          top_failures: [],
          failure_records_truncated: false,
          omitted_failure_record_count: 0,
          warnings: [],
        },
        performance_comparison: {
          status: "available",
          comparability_warnings: [],
          comparisons: [],
        },
        limitations: [],
      },
      slice_analysis: null,
      alert_summary: {
        total_alerts: 0,
        counts_by_severity: { critical: 0, high: 0, warning: 0, info: 0 },
        slice_alerts_truncated: false,
        total_slice_alerts_before_cap: 0,
        alerts: [],
      },
      recommendations: [],
      limitations: [],
    },
  };
}

describe("Phase E QA: Accessibility, Custom Threshold Rendering, and Failure/Recovery States", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("provides WCAG skip link targeting #main-content, named nav landmarks, and route document title", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.endsWith("/health")) {
          return new Response(JSON.stringify({ status: "ok", service: "driftlens-api" }), {
            status: 200,
          });
        }
        if (url.endsWith("/ready")) {
          return new Response(
            JSON.stringify({
              status: "ready",
              database: "ok",
              active_runs: 0,
              max_concurrent_runs: 1,
            }),
            { status: 200 }
          );
        }
        if (url.includes("/api/v1/models")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), {
            status: 200,
          });
        }
        if (url.includes("/api/v1/runs")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
            status: 200,
          });
        }
        return new Response("not found", { status: 404 });
      })
    );

    renderWithWorkspace(
      <AppShell>
        <div>Workspace child</div>
      </AppShell>
    );

    const skipLink = screen.getByRole("link", { name: "Skip to main content" });
    expect(skipLink).toHaveAttribute("href", "#main-content");

    const main = screen.getByRole("main");
    expect(main).toHaveAttribute("id", "main-content");
    expect(main).toHaveAttribute("tabindex", "-1");

    expect(screen.getByRole("complementary", { name: "Workspace navigation" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Primary navigation" })).toBeInTheDocument();

    await waitFor(() => {
      expect(document.title).toBe("Overview — DriftLens");
    });
  });

  it("traps focus inside MobileDrawer and restores focus to trigger button on Escape", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
            status: 200,
          })
      )
    );

    renderWithWorkspace(<DrawerFocusHarness />);

    const trigger = screen.getByRole("button", { name: "Open Drawer Trigger" });
    trigger.focus();
    expect(document.activeElement).toBe(trigger);

    fireEvent.click(trigger);

    const dialog = screen.getByRole("dialog", { name: "Mobile navigation" });
    expect(dialog).toBeInTheDocument();
    expect(
      screen.getByRole("navigation", { name: "Mobile workspace navigation" })
    ).toBeInTheDocument();

    const closeBtn = screen.getByRole("button", { name: "Close navigation menu" });
    await waitFor(() => {
      expect(document.activeElement).toBe(closeBtn);
    });

    // Move to first focusable element inside the drawer, then Shift+Tab wraps to last
    const brandLink = screen.getByRole("link", { name: "DriftLens" });
    brandLink.focus();
    expect(document.activeElement).toBe(brandLink);

    fireEvent.keyDown(window, { key: "Tab", shiftKey: true });
    expect(dialog.contains(document.activeElement)).toBe(true);
    expect(document.activeElement).not.toBe(brandLink);

    // Tab from last focusable wraps back to first focusable (brand link)
    fireEvent.keyDown(window, { key: "Tab", shiftKey: false });
    expect(document.activeElement).toBe(brandLink);

    // Escape closes drawer and restores focus to the trigger button
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(document.activeElement).toBe(trigger);
  });

  it("formats custom high_confidence_threshold (0.85 and 0.875) dynamically without hardcoding 90%", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.includes("/api/v1/runs/run_hc_85")) {
          return new Response(JSON.stringify(buildCustomThresholdRun("run_hc_85", 0.85)), {
            status: 200,
          });
        }
        if (url.includes("/api/v1/runs/run_hc_875")) {
          return new Response(JSON.stringify(buildCustomThresholdRun("run_hc_875", 0.875)), {
            status: 200,
          });
        }
        if (url.includes("/api/v1/models")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), {
            status: 200,
          });
        }
        if (url.includes("/api/v1/runs")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
            status: 200,
          });
        }
        return new Response("not found", { status: 404 });
      })
    );

    const { unmount } = renderWithWorkspace(<SilentFailureInspectorView runId="run_hc_85" />);

    await waitFor(() => {
      expect(screen.getByText("85%")).toBeInTheDocument();
    });
    expect(screen.getByText("42 / 320")).toBeInTheDocument();
    expect(screen.getByText(/confidence >= 85%/i)).toBeInTheDocument();
    expect(screen.queryByText(/90%/)).not.toBeInTheDocument();
    unmount();

    renderWithWorkspace(<SilentFailureInspectorView runId="run_hc_875" />);
    await waitFor(() => {
      expect(screen.getByText("87.5%")).toBeInTheDocument();
    });
    expect(screen.getByText(/confidence >= 87\.5%/i)).toBeInTheDocument();
    expect(screen.queryByText(/90%/)).not.toBeInTheDocument();
  });

  it("classifies network error (status 0) cleanly, never retries demo POST, and links to Run History", async () => {
    const cNetwork = classifyRunExecutionError(
      new DriftLensApiError(0, "network_error", "Failed to fetch")
    );
    expect(cNetwork.title).toMatch(/Network or Request Timeout/i);
    expect(cNetwork.shouldCheckHistory).toBe(true);
    expect(cNetwork.message).toMatch(/does not automatically stop server-side analysis/i);

    let demoPostCalls = 0;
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
                  description: "Performance degradation scenario",
                  row_count: 2000,
                  is_synthetic: true,
                },
              ],
            }),
            { status: 200 }
          );
        }
        if (url.endsWith("/api/v1/demo/runs") && init?.method === "POST") {
          demoPostCalls += 1;
          return new Response(
            JSON.stringify({
              error: {
                code: "service_unavailable",
                message: "Monitoring execution slot busy",
                details: null,
              },
            }),
            { status: 503 }
          );
        }
        if (url.includes("/api/v1/models")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), {
            status: 200,
          });
        }
        if (url.includes("/api/v1/runs")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
            status: 200,
          });
        }
        return new Response("not found", { status: 404 });
      })
    );

    renderWithWorkspace(<NewRunWorkspace />);

    const runBtn = await screen.findByRole("button", {
      name: /Run Demo Scenario/i,
    });
    fireEvent.click(runBtn);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/Monitoring Capacity or Database Unavailable \(HTTP 503\)/i);
    expect(screen.getByRole("link", { name: "Run History" })).toHaveAttribute("href", "/history");
    expect(demoPostCalls).toBe(1);
  });

  it("displays HTTP 404 Run not found cleanly and surfaces HTTP 409 model registration conflicts", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.includes("/api/v1/runs/missing_run_id")) {
          return new Response(
            JSON.stringify({
              error: {
                code: "not_found",
                message: "Monitoring run 'missing_run_id' not found",
                details: null,
              },
            }),
            { status: 404 }
          );
        }
        if (url.endsWith("/api/v1/models") && init?.method === "POST") {
          return new Response(
            JSON.stringify({
              error: {
                code: "conflict",
                message: "Model 'loan_default' already exists",
                details: null,
              },
            }),
            { status: 409 }
          );
        }
        if (url.includes("/api/v1/models")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), {
            status: 200,
          });
        }
        if (url.includes("/api/v1/runs")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
            status: 200,
          });
        }
        return new Response("not found", { status: 404 });
      })
    );

    const { unmount } = renderWithWorkspace(
      <SilentFailureInspectorView runId="missing_run_id" />
    );

    expect(await screen.findByText("Monitoring Run Not Found")).toBeInTheDocument();
    expect(screen.getByText(/Unknown monitoring run identifier/i)).toBeInTheDocument();
    unmount();

    renderWithWorkspace(<ModelRegistryView />);

    await screen.findByText(/No models registered/i);
    fireEvent.click(screen.getByTestId("toggle-register-model"));

    fireEvent.change(screen.getByLabelText(/Model Name/i), {
      target: { value: "Loan Default Classifier" },
    });
    fireEvent.change(screen.getByLabelText(/Model Identifier \(optional\)/i), {
      target: { value: "loan_default" },
    });
    fireEvent.click(screen.getByTestId("submit-register-model"));

    const conflictAlert = await screen.findByRole("alert");
    expect(conflictAlert).toHaveTextContent(/Model 'loan_default' already exists/i);
  });
});
