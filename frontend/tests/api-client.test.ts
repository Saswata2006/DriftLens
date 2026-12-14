import { describe, expect, it } from "vitest";
import { DriftLensApiError, parseApiError } from "@/lib/api/client";
import { unifiedReportSchema } from "@/lib/schemas/api";

describe("API error parsing & Zod v4 lossless report schema", () => {
  it("parses structured DriftLens error envelopes", async () => {
    const resp = new Response(
      JSON.stringify({
        error: {
          code: "conflict",
          message: "Model already exists.",
          details: { model_id: "m1" },
        },
      }),
      { status: 409, headers: { "Content-Type": "application/json" } }
    );
    const err = await parseApiError(resp);
    expect(err).toBeInstanceOf(DriftLensApiError);
    expect(err.status).toBe(409);
    expect(err.code).toBe("conflict");
    expect(err.message).toBe("Model already exists.");
  });

  it("falls back safely for non-JSON error responses", async () => {
    for (const status of [404, 413, 422, 503]) {
      const resp = new Response("plain error", { status });
      const err = await parseApiError(resp);
      expect(err.status).toBe(status);
      expect(err.message.length).toBeGreaterThan(5);
    }
  });

  it("preserves configuration metadata and loose keys under Zod v4 unifiedReportSchema", () => {
    const parsed = unifiedReportSchema.parse({
      schema_version: "1.0.0",
      overall_status: "healthy",
      model_monitoring: {
        validation_passed: true,
        capability: {
          mode: "full",
          can_monitor_features: true,
          can_monitor_predictions: true,
          reference_labeled: true,
          current_labeled: true,
          can_evaluate_reference_performance: true,
          can_evaluate_current_performance: true,
          can_compare_performance: true,
        },
      },
      alert_summary: {
        total_alerts: 0,
        counts_by_severity: { critical: 0, high: 0, warning: 0, info: 0 },
      },
      drift_config: { alpha: 0.05 },
      monitoring_config: { high_confidence_threshold: 0.85 },
      runtime_metadata: { engine: "driftlens" },
      future_non_breaking_field: "preserved",
    });

    expect(parsed.drift_config).toEqual({ alpha: 0.05 });
    expect(parsed.monitoring_config).toEqual({ high_confidence_threshold: 0.85 });
    expect(parsed.runtime_metadata).toEqual({ engine: "driftlens" });
    expect((parsed as Record<string, unknown>).future_non_breaking_field).toBe("preserved");
  });
});
