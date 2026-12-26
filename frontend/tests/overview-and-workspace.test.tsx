import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  KpiOverviewGrid,
  PerformanceComparisonTable,
} from "@/components/monitoring/ReportSummaryPanels";
import type { MonitoringRunDetail } from "@/lib/schemas/api";
import { QueryProvider } from "@/providers/QueryProvider";
import { WorkspaceProvider, useWorkspace } from "@/providers/WorkspaceProvider";

function WorkspaceProbe() {
  const { selectedModelId, selectedVersionId, selectedRunId, isLoadingModels, isLoadingRuns } =
    useWorkspace();
  return (
    <div data-testid="probe">
      {isLoadingModels || isLoadingRuns
        ? "loading"
        : `${selectedModelId ?? "none"}|${selectedVersionId ?? "none"}|${selectedRunId ?? "none"}`}
    </div>
  );
}

const UNLABELED_RUN: MonitoringRunDetail = {
  run_id: "run_unlabeled",
  model_id: "demo_loan_default",
  version_id: "v1",
  created_at: "2026-01-01T00:00:00Z",
  execution_status: "completed",
  overall_status: "limited_visibility",
  reference_row_count: 5000,
  current_row_count: 2000,
  reference_fingerprint: "aaa",
  current_fingerprint: "bbb",
  schema_version: "1.0.0",
  duration_ms: 250,
  error_message: null,
  data_contract: {},
  configs: {},
  report: {
    schema_version: "1.0.0",
    overall_status: "limited_visibility",
    status_reasons: ["Current dataset has 0% ground-truth labels."],
    analytical_availability: {
      input_drift: "available",
      performance: "unavailable",
    },
    input_drift: {
      total_features: 8,
      evaluated_features: 8,
      drifted_features: 1,
      drift_share: 0.125,
      evaluation_coverage: 1,
      dataset_status: "stable",
      quality_blocking_errors: [],
      quality_warnings: [],
      feature_results: [],
    },
    model_monitoring: {
      validation_passed: true,
      blocking_errors: [],
      quality_warnings: [],
      reference_label_coverage_pct: 100,
      current_label_coverage_pct: 0,
      capability: {
        mode: "features_and_predictions",
        can_monitor_features: true,
        can_monitor_predictions: true,
        reference_labeled: true,
        current_labeled: false,
        can_evaluate_reference_performance: true,
        can_evaluate_current_performance: false,
        can_compare_performance: false,
        notes: [],
      },
      current_performance: {
        status: "unavailable",
        total_count: 2000,
        eligible_count: 0,
        label_coverage_pct: 0,
        accuracy: null,
        f1_score: null,
        unavailable_reasons: { accuracy: "Missing ground truth" },
        warnings: [],
      },
      current_calibration: {
        status: "unavailable",
        eligible_count: 0,
        num_bins: 10,
        ece: null,
        bins: [],
        warnings: [],
      },
      current_silent_failures: {
        status: "unavailable",
        confidence_threshold: 0.9,
        total_records: 2000,
        labeled_eligible_records: 0,
        high_confidence_labeled_records: 0,
        high_confidence_incorrect_count: 0,
        high_confidence_error_rate: null,
        false_positive_count: 0,
        false_negative_count: 0,
        top_failures: [],
        failure_records_truncated: false,
        omitted_failure_record_count: 0,
        warnings: [],
      },
      performance_comparison: {
        status: "unavailable",
        comparability_warnings: [],
        comparisons: [],
      },
      limitations: [],
    },
    slice_analysis: null,
    alert_summary: {
      total_alerts: 1,
      counts_by_severity: { critical: 0, high: 0, warning: 1, info: 0 },
      slice_alerts_truncated: false,
      total_slice_alerts_before_cap: 0,
      alerts: [],
    },
    recommendations: [],
    limitations: [],
  },
};

const FLAGSHIP_DEGRADED_RUN: MonitoringRunDetail = {
  ...UNLABELED_RUN,
  run_id: "run_degraded",
  overall_status: "critical",
  report: {
    ...UNLABELED_RUN.report,
    overall_status: "critical",
    input_drift: {
      total_features: 8,
      evaluated_features: 8,
      drifted_features: 0,
      drift_share: 0,
      evaluation_coverage: 1,
      dataset_status: "stable",
      quality_blocking_errors: [],
      quality_warnings: [],
      feature_results: [],
    },
    model_monitoring: {
      ...UNLABELED_RUN.report.model_monitoring,
      current_label_coverage_pct: 100,
      reference_performance: {
        status: "available",
        total_count: 5000,
        eligible_count: 5000,
        label_coverage_pct: 100,
        accuracy: 0.7196,
        f1_score: 0.490552,
        unavailable_reasons: {},
        warnings: [],
      },
      current_performance: {
        status: "available",
        total_count: 2000,
        eligible_count: 2000,
        label_coverage_pct: 100,
        accuracy: 0.5135,
        f1_score: 0.416317,
        unavailable_reasons: {},
        warnings: [],
      },
      current_calibration: {
        status: "available",
        eligible_count: 2000,
        num_bins: 10,
        ece: 0.298506,
        bins: [],
        warnings: [],
      },
      current_silent_failures: {
        status: "available",
        confidence_threshold: 0.9,
        total_records: 2000,
        labeled_eligible_records: 2000,
        high_confidence_labeled_records: 147,
        high_confidence_incorrect_count: 50,
        high_confidence_error_rate: 50 / 147,
        false_positive_count: 42,
        false_negative_count: 8,
        top_failures: [],
        failure_records_truncated: false,
        omitted_failure_record_count: 0,
        warnings: [],
      },
      performance_comparison: {
        status: "available",
        comparability_warnings: [],
        comparisons: [
          {
            metric_name: "accuracy",
            reference_value: 0.7196,
            current_value: 0.5135,
            absolute_change: -0.2061,
            relative_change: -0.2864,
            expected_direction: "higher_is_better",
            degradation_status: "degraded",
            tolerance: 0.05,
            limitations: [],
          },
        ],
      },
    },
  },
};

describe("Null metrics, flagship delta formatting, and workspace selection consistency", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("renders Unavailable instead of zero for unlabeled monitoring runs", () => {
    render(<KpiOverviewGrid run={UNLABELED_RUN} />);
    const unavailableLabels = screen.getAllByText("Unavailable");
    // Accuracy, F1, Calibration ECE, and High-Conf Error Rate must all be Unavailable
    expect(unavailableLabels.length).toBeGreaterThanOrEqual(4);
    expect(screen.queryByText("0.00%")).not.toBeInTheDocument();
    expect(screen.queryByText(/Confirmed HC failures: 0 \/ 0/)).not.toBeInTheDocument();
  });

  it("renders flagship accuracy percentage-point delta and 50/147 silent failures cleanly", () => {
    render(
      <>
        <KpiOverviewGrid run={FLAGSHIP_DEGRADED_RUN} />
        <PerformanceComparisonTable run={FLAGSHIP_DEGRADED_RUN} />
      </>
    );
    expect(screen.getByText("51.35%")).toBeInTheDocument();
    expect(screen.getAllByText("-20.61 pp").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("0 / 8")).toBeInTheDocument();
    expect(screen.getByText("0.4163")).toBeInTheDocument();
    expect(screen.getByText("0.2985")).toBeInTheDocument();
    expect(screen.getByText(/Confirmed HC failures: 50 \/ 147/)).toBeInTheDocument();
  });

  it("clears stale or incompatible persisted workspace IDs upon API revalidation", async () => {
    window.localStorage.setItem(
      "driftlens-workspace-selection",
      JSON.stringify({
        modelId: "deleted_model",
        versionId: "deleted_version",
        runId: "deleted_run",
      })
    );

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.includes("/api/v1/models")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  model_id: "real_model",
                  name: "Real Model",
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
        if (url.includes("/api/v1/runs")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  run_id: "real_run_1",
                  model_id: "real_model",
                  version_id: "real_ver",
                  created_at: "2026-01-01T00:00:00Z",
                  execution_status: "completed",
                  overall_status: "healthy",
                  reference_row_count: 5000,
                  current_row_count: 2000,
                  reference_fingerprint: "abc",
                  current_fingerprint: "def",
                  schema_version: "1.0.0",
                  duration_ms: 100,
                },
              ],
              total: 1,
              limit: 50,
              offset: 0,
            }),
            { status: 200 }
          );
        }
        return new Response("not found", { status: 404 });
      })
    );

    render(
      <QueryProvider>
        <WorkspaceProvider>
          <WorkspaceProbe />
        </WorkspaceProvider>
      </QueryProvider>
    );

    await waitFor(() => {
      // Stale modelId/versionId cleared; runId auto-reconciled to first valid persisted run
      expect(screen.getByTestId("probe")).toHaveTextContent("none|none|real_run_1");
    });
  });
});
