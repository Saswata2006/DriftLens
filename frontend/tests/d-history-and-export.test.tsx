import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HistoryWorkspaceView } from "@/features/history/HistoryWorkspaceView";
import {
  buildReportExportFilename,
  buildSeriesPlotArrays,
  partitionHistoryPoints,
  serializeSanitizedRunReport,
  sortHistoryChronologically,
  triggerJsonDownload,
} from "@/lib/analytics/history";
import type { HistoryPoint, MonitoringRunDetail } from "@/lib/schemas/api";
import { QueryProvider } from "@/providers/QueryProvider";
import { ThemeProvider } from "@/providers/ThemeProvider";
import { WorkspaceProvider } from "@/providers/WorkspaceProvider";

function renderHistoryView() {
  return render(
    <ThemeProvider>
      <QueryProvider>
        <WorkspaceProvider>
          <HistoryWorkspaceView />
        </WorkspaceProvider>
      </QueryProvider>
    </ThemeProvider>
  );
}

function makePoint(overrides: Partial<HistoryPoint> = {}): HistoryPoint {
  return {
    run_id: "run_001",
    model_id: "loan_v1",
    version_id: "ver_1",
    version: "1.0.0",
    execution_timestamp: "2026-01-01T10:00:00Z",
    execution_status: "completed",
    overall_status: "healthy",
    reference_row_count: 5000,
    current_row_count: 2000,
    reference_fingerprint: "aaaabbbbccccdddd",
    current_fingerprint: "1111222233334444",
    evaluated_features: 8,
    drifted_features: 0,
    drift_share: 0,
    reference_label_coverage_pct: 100,
    current_label_coverage_pct: 100,
    accuracy: 0.72,
    f1_score: 0.5,
    roc_auc: 0.74,
    brier_score: 0.18,
    log_loss: 0.55,
    ece: 0.02,
    mce: 0.1,
    high_confidence_error_rate: 0.05,
    high_confidence_incorrect_count: 5,
    alert_info_count: 1,
    alert_warning_count: 2,
    alert_high_count: 0,
    alert_critical_count: 0,
    total_alerts: 3,
    ...overrides,
  };
}

describe("Phase D: Historical Comparability Safeguards, Pagination & Sanitized Export", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("sorts chronologically with deterministic tie-breaking and preserves single-run marker mode", () => {
    const p2 = makePoint({ run_id: "run_b", execution_timestamp: "2026-01-02T00:00:00Z" });
    const p1b = makePoint({ run_id: "run_a2", execution_timestamp: "2026-01-01T00:00:00Z" });
    const p1a = makePoint({ run_id: "run_a1", execution_timestamp: "2026-01-01T00:00:00Z" });

    const sorted = sortHistoryChronologically([p2, p1b, p1a]);
    expect(sorted.map((p) => p.run_id)).toEqual(["run_a1", "run_a2", "run_b"]);

    const single = partitionHistoryPoints([p1a], []);
    expect(single.series).toHaveLength(1);
    expect(single.series[0].canConnectLines).toBe(false);
    expect(single.canConnectAcrossSeries).toBe(false);
  });

  it("partitions incompatible versions/fingerprints and disconnects lines on contract/config warnings or null gaps", () => {
    const p1 = makePoint({
      run_id: "r1",
      version_id: "v1",
      version: "1.0.0",
      reference_fingerprint: "ref_alpha_111111",
      execution_timestamp: "2026-01-01T00:00:00Z",
      accuracy: 0.72,
      current_label_coverage_pct: 100,
    });
    const p2 = makePoint({
      run_id: "r2",
      version_id: "v1",
      version: "1.0.0",
      reference_fingerprint: "ref_alpha_111111",
      execution_timestamp: "2026-01-02T00:00:00Z",
      accuracy: null,
      current_label_coverage_pct: 0, // >15pp drop + null metric
    });
    const p3 = makePoint({
      run_id: "r3",
      version_id: "v2",
      version: "2.0.0",
      reference_fingerprint: "ref_alpha_111111",
      execution_timestamp: "2026-01-03T00:00:00Z",
      accuracy: 0.78,
    });
    const p4 = makePoint({
      run_id: "r4",
      version_id: "v1",
      version: "1.0.0",
      reference_fingerprint: "ref_beta_2222222",
      execution_timestamp: "2026-01-04T00:00:00Z",
      accuracy: 0.7,
    });

    // Different version and reference fingerprint -> 3 isolated series!
    const partDiffBaselines = partitionHistoryPoints(
      [p1, p2, p3, p4],
      [
        "History spans 2 different model versions; trends may reflect model changes.",
        "History spans 2 different reference dataset fingerprints.",
      ]
    );
    expect(partDiffBaselines.series).toHaveLength(3);
    expect(partDiffBaselines.canConnectAcrossSeries).toBe(false);

    // Within v1+ref_alpha, p1->p2 has a >15pp coverage gap -> explicit null break inserted & p2 accuracy stays null
    const arrays = buildSeriesPlotArrays(partDiffBaselines.series[0], "accuracy");
    expect(arrays.y).toEqual([72, null, null]);

    // When backend warns about unpartitionable data contracts or configurations -> ALL lines forced off!
    const unpartitionable = partitionHistoryPoints(
      [p1, makePoint({ ...p1, run_id: "r1b", execution_timestamp: "2026-01-05T00:00:00Z" })],
      ["History spans runs with different monitoring or drift configurations."]
    );
    expect(unpartitionable.signals.hasUnpartitionableDifference).toBe(true);
    expect(unpartitionable.series[0].canConnectLines).toBe(false);
  });

  it("generates safe deterministic filenames, strips record IDs, preserves nulls, and revokes blob URLs", () => {
    const filename = buildReportExportFilename({
      model_id: "../bad/model?name",
      version_id: "1.0.0",
      run_id: "run_abc123",
    });
    expect(filename).toBe("driftlens-report-.._bad_model_name-1.0.0-run_abc123.json");
    expect(filename).not.toContain("/");

    const detail: MonitoringRunDetail = {
      run_id: "run_export",
      model_id: "m1",
      version_id: "v1",
      created_at: "2026-01-01T00:00:00Z",
      execution_status: "completed",
      overall_status: "limited_visibility",
      reference_row_count: 5000,
      current_row_count: 2000,
      reference_fingerprint: "aaa",
      current_fingerprint: "bbb",
      schema_version: "1.0.0",
      duration_ms: 120,
      error_message: null,
      data_contract: {},
      configs: {},
      report: {
        schema_version: "1.0.0",
        overall_status: "limited_visibility",
        status_reasons: ["Unlabeled current batch"],
        analytical_availability: { current_performance: "unavailable" },
        input_drift: null,
        model_monitoring: {
          validation_passed: true,
          blocking_errors: [],
          quality_warnings: [],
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
            unavailable_reasons: {},
            warnings: [],
          },
          current_silent_failures: {
            status: "available",
            confidence_threshold: 0.9,
            total_records: 10,
            labeled_eligible_records: 10,
            high_confidence_labeled_records: 2,
            high_confidence_incorrect_count: 1,
            false_positive_count: 1,
            false_negative_count: 0,
            top_failures: [
              {
                record_id: "SHOULD_BE_STRIPPED",
                row_index: 4,
                predicted_label: 1,
                actual_label: 0,
                probability: 0.95,
                confidence: 0.95,
                error_type: "false_positive",
              },
            ],
            failure_records_truncated: false,
            omitted_failure_record_count: 0,
            warnings: [],
          },
          limitations: [],
        },
        slice_analysis: null,
        alert_summary: {
          total_alerts: 4,
          counts_by_severity: { critical: 0, high: 1, warning: 3, info: 0 },
          slice_alerts_truncated: false,
          total_slice_alerts_before_cap: 0,
          alerts: [],
        },
        recommendations: [],
        limitations: [],
      },
    };

    const json = serializeSanitizedRunReport(detail);
    const parsed = JSON.parse(json) as MonitoringRunDetail;
    expect(parsed.schema_version).toBe("1.0.0");
    expect(parsed.report.model_monitoring.current_performance?.accuracy).toBeNull();
    expect(parsed.report.alert_summary.counts_by_severity.warning).toBe(3);
    expect(
      parsed.report.model_monitoring.current_silent_failures?.top_failures[0].record_id
    ).toBeNull();

    const createSpy = vi.fn(() => "blob:mock-url");
    const revokeSpy = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: createSpy, revokeObjectURL: revokeSpy });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    triggerJsonDownload(filename, json);
    expect(createSpy).toHaveBeenCalledTimes(1);
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(revokeSpy).toHaveBeenCalledWith("blob:mock-url");
  });

  it("renders empty history cleanly and supports model/version filtering, pagination, and separated execution vs analytical status", async () => {
    const historyUrls: string[] = [];

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.includes("/api/v1/models/loan_v1/history")) {
          historyUrls.push(url);
          if (url.includes("version_id=ver_empty")) {
            return new Response(
              JSON.stringify({
                model_id: "loan_v1",
                version_id: "ver_empty",
                total: 0,
                limit: 50,
                offset: 0,
                comparability_warnings: [],
                points: [],
              }),
              { status: 200 }
            );
          }
          const isPage2 = url.includes("offset=10");
          return new Response(
            JSON.stringify({
              model_id: "loan_v1",
              version_id: null,
              total: 12,
              limit: 10,
              offset: isPage2 ? 10 : 0,
              comparability_warnings: [
                "Current label coverage varies substantially across runs (0.0% to 100.0%).",
              ],
              points: [
                makePoint({
                  run_id: isPage2 ? "run_page2_1" : "run_crit_completed",
                  execution_status: "completed",
                  overall_status: "critical",
                  accuracy: 0.5135,
                  alert_critical_count: 1,
                  alert_high_count: 37,
                  alert_warning_count: 20,
                  alert_info_count: 0,
                  total_alerts: 58,
                }),
                makePoint({
                  run_id: isPage2 ? "run_page2_2" : "run_unlabeled",
                  execution_status: "completed",
                  overall_status: "limited_visibility",
                  accuracy: null,
                  f1_score: null,
                  ece: null,
                  current_label_coverage_pct: 0,
                }),
              ],
            }),
            { status: 200 }
          );
        }
        if (url.endsWith("/api/v1/models/loan_v1")) {
          return new Response(
            JSON.stringify({
              model_id: "loan_v1",
              name: "Loan V1",
              description: null,
              task_type: "binary_classification",
              created_at: "2026-01-01T00:00:00Z",
              metadata: {},
              versions: [
                {
                  version_id: "ver_1",
                  model_id: "loan_v1",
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
                {
                  version_id: "ver_empty",
                  model_id: "loan_v1",
                  version: "2.0.0",
                  data_contract: {
                    monitoring_mode: "full",
                    numerical_features: ["age"],
                    categorical_features: [],
                    positive_label: 1,
                    negative_label: 0,
                  },
                  created_at: "2026-01-02T00:00:00Z",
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
                  model_id: "loan_v1",
                  name: "Loan V1",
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
            JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }),
            { status: 200 }
          );
        }
        return new Response("not found", { status: 404 });
      })
    );

    renderHistoryView();

    await waitFor(() => {
      expect(screen.getByTestId("history-comparability-banner")).toBeInTheDocument();
    });

    // Critical run preserves execution_status="completed" separately from overall_status="critical", and full severity counts 1 / 37 / 20 / 0
    expect(screen.getByText("run_crit_completed")).toBeInTheDocument();
    expect(screen.getAllByText("completed").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("1 / 37 / 20 / 0")).toBeInTheDocument();
    expect(screen.getByText("51.35%")).toBeInTheDocument();
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThanOrEqual(2);

    // Server-side page size & Next pagination
    fireEvent.change(screen.getByLabelText("Page Size"), {
      target: { value: "10" },
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Next/i })).not.toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    await waitFor(() => {
      expect(screen.getByText("run_page2_1")).toBeInTheDocument();
    });

    // Server-side version filter showing empty history state
    fireEvent.change(screen.getByLabelText("Version (Server Filter)"), {
      target: { value: "ver_empty" },
    });
    await waitFor(() => {
      expect(screen.getByText("No historical runs for this selection")).toBeInTheDocument();
    });
    expect(historyUrls.some((u) => u.includes("version_id=ver_empty"))).toBe(true);
  });
});
