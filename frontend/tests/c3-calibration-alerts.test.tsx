import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AlertCenterView } from "@/features/alerts/AlertCenterView";
import { CalibrationLabView } from "@/features/calibration/CalibrationLabView";
import { SilentFailureInspectorView } from "@/features/failures/SilentFailureInspectorView";
import type { MonitoringRunDetail } from "@/lib/schemas/api";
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

function buildRichRun(runId: string, overallStatus: MonitoringRunDetail["overall_status"]): MonitoringRunDetail {
  return {
    run_id: runId,
    model_id: "loan_v1",
    version_id: "ver_1",
    created_at: "2026-01-01T00:00:00Z",
    execution_status: "completed",
    overall_status: overallStatus,
    reference_row_count: 5000,
    current_row_count: 2000,
    reference_fingerprint: "aaaa",
    current_fingerprint: "bbbb",
    schema_version: "1.0.0",
    duration_ms: 420,
    error_message: null,
    data_contract: {},
    configs: {},
    report: {
      schema_version: "1.0.0",
      overall_status: overallStatus,
      status_reasons: ["1 critical alert(s) triggered."],
      analytical_availability: {
        reference_calibration: "available",
        current_calibration: "available",
        current_silent_failures: "available",
      },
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
        reference_calibration: {
          status: "available",
          eligible_count: 5000,
          num_bins: 2,
          ece: 0.018,
          mce: 0.04,
          brier_score: 0.18,
          log_loss: 0.55,
          mean_predicted_probability: 0.24,
          observed_positive_frequency: 0.24,
          bins: [
            {
              bin_index: 0,
              lower_bound: 0.0,
              upper_bound: 0.5,
              count: 4500,
              mean_predicted_probability: 0.18,
              observed_positive_frequency: 0.17,
              absolute_gap: 0.01,
            },
            {
              bin_index: 1,
              lower_bound: 0.5,
              upper_bound: 1.0,
              count: 500,
              mean_predicted_probability: 0.72,
              observed_positive_frequency: 0.76,
              absolute_gap: 0.04,
            },
          ],
          warnings: [],
        },
        current_calibration: {
          status: "available",
          eligible_count: 2000,
          num_bins: 2,
          ece: 0.2985,
          mce: 0.3501,
          brier_score: 0.31,
          log_loss: 0.85,
          mean_predicted_probability: 0.25,
          observed_positive_frequency: 0.45,
          bins: [
            {
              bin_index: 0,
              lower_bound: 0.0,
              upper_bound: 0.5,
              count: 1996,
              mean_predicted_probability: 0.12,
              observed_positive_frequency: 0.42,
              absolute_gap: 0.3,
            },
            {
              bin_index: 1,
              lower_bound: 0.5,
              upper_bound: 1.0,
              count: 0,
              mean_predicted_probability: null,
              observed_positive_frequency: null,
              absolute_gap: null,
            },
          ],
          warnings: [
            "1 of 2 calibration bins are empty.",
            "MCE comes from bin with sparse observations.",
          ],
        },
        current_silent_failures: {
          status: "available",
          confidence_threshold: 0.9,
          total_records: 2000,
          labeled_eligible_records: 2000,
          high_confidence_labeled_records: 147,
          high_confidence_incorrect_count: 50,
          overall_error_rate: 0.4865,
          high_confidence_error_rate: 50 / 147,
          high_confidence_coverage: 147 / 2000,
          silent_failure_rate: 50 / 2000,
          false_positive_count: 4,
          false_negative_count: 46,
          top_failures: [
            {
              record_id: null,
              row_index: 336,
              predicted_label: 0,
              actual_label: 1,
              probability: 0.0274,
              confidence: 0.9726,
              error_type: "false_negative",
            },
          ],
          failure_records_truncated: true,
          omitted_failure_record_count: 49,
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
        total_alerts: 58,
        counts_by_severity: { critical: 1, high: 37, warning: 20, info: 0 },
        slice_alerts_truncated: true,
        total_slice_alerts_before_cap: 48,
        alerts: [
          {
            alert_id: `alert_crit_${runId}`,
            alert_type: "model_performance",
            severity: "critical",
            affected_entity: "silent_failures",
            metric_name: "high_confidence_error_rate",
            observed_value: 0.3401,
            reference_value: null,
            threshold: 0.3,
            evidence_summary: `50/147 HC predictions wrong in ${runId}`,
            sample_support: 147,
            warnings: [],
            recommended_action: "Audit high-confidence failures.",
          },
          {
            alert_id: `alert_cal_${runId}`,
            alert_type: "calibration",
            severity: "warning",
            affected_entity: "calibration",
            metric_name: "ece",
            observed_value: 0.2985,
            reference_value: 0.018,
            threshold: 0.03,
            evidence_summary: "Calibration deteriorated.",
            sample_support: 2000,
            warnings: [],
            recommended_action: "Evaluate recalibration.",
          },
        ],
      },
      recommendations: [],
      limitations: [],
    },
  };
}

describe("Subphase C3: Calibration Lab, Alert Center, Truncation & Context Switching", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("renders empty calibration bins as Empty/Unavailable and surfaces sparse-bin warnings", async () => {
    const run = buildRichRun("run_cal_1", "critical");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.includes("/api/v1/runs/run_cal_1")) {
          return new Response(JSON.stringify(run), { status: 200 });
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

    renderWithWorkspace(<CalibrationLabView runId="run_cal_1" />);

    await waitFor(() => {
      expect(screen.getByTestId("calibration-sparse-warnings")).toBeInTheDocument();
    });
    expect(
      screen.getByText(/1 of 2 calibration bins are empty/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/MCE comes from bin with sparse observations/i)
    ).toBeInTheDocument();
    expect(screen.getAllByText("Empty bin (0 samples)").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("0.2985")).toBeInTheDocument();
  });

  it("preserves authoritative full severity counts despite truncated exported alerts and updates on run switch", async () => {
    const runA = buildRichRun("run_a", "critical");
    const runB = buildRichRun("run_b", "warning");
    runB.report.alert_summary.total_alerts = 2;
    runB.report.alert_summary.counts_by_severity = {
      critical: 0,
      high: 0,
      warning: 2,
      info: 0,
    };
    runB.report.alert_summary.slice_alerts_truncated = false;
    runB.report.alert_summary.total_slice_alerts_before_cap = 0;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.includes("/api/v1/runs/run_a")) {
          return new Response(JSON.stringify(runA), { status: 200 });
        }
        if (url.includes("/api/v1/runs/run_b")) {
          return new Response(JSON.stringify(runB), { status: 200 });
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

    const { rerender } = renderWithWorkspace(<AlertCenterView runId="run_a" />);

    await waitFor(() => {
      expect(screen.getByTestId("alerts-truncation-notice")).toBeInTheDocument();
    });
    // Authoritative count 58 even though only 2 alert details were exported
    expect(screen.getByText("58")).toBeInTheDocument();
    expect(
      screen.getByText(/50\/147 HC predictions wrong in run_a/)
    ).toBeInTheDocument();

    // Filter alerts by severity=critical
    fireEvent.change(screen.getByLabelText("Filter alerts by severity"), {
      target: { value: "critical" },
    });
    expect(
      screen.queryByText("Calibration deteriorated.")
    ).not.toBeInTheDocument();

    // Switching runId updates rendered alerts and never leaks stale run_a alert text
    rerender(
      <ThemeProvider>
        <QueryProvider>
          <WorkspaceProvider>
            <AlertCenterView runId="run_b" />
          </WorkspaceProvider>
        </QueryProvider>
      </ThemeProvider>
    );

    await waitFor(() => {
      expect(
        screen.getByText(/50\/147 HC predictions wrong in run_b/)
      ).toBeInTheDocument();
    });
    expect(
      screen.queryByText(/50\/147 HC predictions wrong in run_a/)
    ).not.toBeInTheDocument();
  });

  it("shows silent failure truncation warning and keeps sanitized record_id hidden", async () => {
    const run = buildRichRun("run_sf_1", "critical");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.includes("/api/v1/runs/run_sf_1")) {
          return new Response(JSON.stringify(run), { status: 200 });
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

    renderWithWorkspace(<SilentFailureInspectorView runId="run_sf_1" />);

    await waitFor(() => {
      expect(screen.getByText("50 / 147")).toBeInTheDocument();
    });
    expect(screen.getByText("34.01%")).toBeInTheDocument();
    expect(
      screen.getByText(/Export list is truncated \(1 of 50 total confirmed HC failures\)/i)
    ).toBeInTheDocument();
    expect(screen.getByText("#336")).toBeInTheDocument();
    expect(screen.queryByText(/Record ID/i)).not.toBeInTheDocument();
  });
});
