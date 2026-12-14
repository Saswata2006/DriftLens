import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ConfusionMatrix } from "@/components/charts/ConfusionMatrix";
import {
  buildConfusionMatrixCells,
  formatPValue,
  getFeatureMetricNumber,
} from "@/lib/analytics/helpers";
import { getPlotlyThemeLayout } from "@/lib/charts/theme";
import type { ConfusionMatrixResult, FeatureDriftResult } from "@/lib/schemas/api";

const NUM_FEATURE: FeatureDriftResult = {
  feature_name: "income",
  feature_type: "numerical",
  reference_count: 5000,
  current_count: 2000,
  reference_missing_count: 0,
  current_missing_count: 0,
  reference_excluded_count: 0,
  current_excluded_count: 0,
  metrics: {
    ks_statistic: 0.421,
    ks_p_value: 1.2e-12,
    psi: 0.61,
    wasserstein_distance: 15420.5,
    normalized_wasserstein: 0.89,
    jensen_shannon_distance: 0.34,
  },
  primary_test_name: "ks_2samp",
  raw_p_value: 1.2e-12,
  adjusted_p_value: 4.8e-12,
  is_statistically_significant: true,
  is_practically_significant: true,
  status: "significant_drift",
  severity: "high",
  drift_detected: true,
  reasons: ["Significant shift"],
  warnings: [],
  limitations: [],
};

const CAT_FEATURE: FeatureDriftResult = {
  feature_name: "loan_purpose",
  feature_type: "categorical",
  reference_count: 5000,
  current_count: 2000,
  reference_missing_count: 0,
  current_missing_count: 0,
  reference_excluded_count: 0,
  current_excluded_count: 0,
  metrics: {
    psi: 0.18,
    jensen_shannon_distance: 0.15,
    chi2_statistic: 42.1,
    chi2_p_value: 0.0002,
    chi2_assumptions_met: true,
  },
  primary_test_name: "chi2_contingency",
  raw_p_value: 0.0002,
  adjusted_p_value: 0.0008,
  is_statistically_significant: true,
  is_practically_significant: true,
  status: "moderate_drift",
  severity: "moderate",
  drift_detected: true,
  reasons: [],
  warnings: [],
  limitations: [],
};

const SMALL_BIZ_CM: ConfusionMatrixResult = {
  labels: [0, 1],
  eligible_count: 180,
  tn: 15,
  fp: 62,
  fn: 96,
  tp: 7,
  raw_matrix: [
    [15, 62],
    [96, 7],
  ],
  normalized_matrix: [
    [15 / 77, 62 / 77],
    [96 / 103, 7 / 103],
  ],
};

const ZERO_ROW_CM: ConfusionMatrixResult = {
  labels: ["no", "yes"],
  eligible_count: 10,
  tn: 0,
  fp: 0,
  fn: 4,
  tp: 6,
  raw_matrix: [
    [0, 0],
    [4, 6],
  ],
  normalized_matrix: [
    [null, null],
    [0.4, 0.6],
  ],
};

describe("Subphase C1: Drift Explorer, Performance & Visualization Utilities", () => {
  it("enforces strict numerical vs categorical metric separation and scientific p-value formatting", () => {
    expect(getFeatureMetricNumber(NUM_FEATURE, "ks_statistic")).toBe(0.421);
    expect(getFeatureMetricNumber(NUM_FEATURE, "chi2_statistic")).toBeNull();
    expect(getFeatureMetricNumber(CAT_FEATURE, "chi2_statistic")).toBe(42.1);
    expect(getFeatureMetricNumber(CAT_FEATURE, "ks_statistic")).toBeNull();

    expect(formatPValue(1.2e-12)).toBe("1.20e-12");
    expect(formatPValue(0.0421)).toBe("0.0421");
    expect(formatPValue(null)).toBe("Unavailable");
  });

  it("maps confusion matrix [[TN, FP], [FN, TP]] cells and handles zero-denominator rows safely", () => {
    const cells = buildConfusionMatrixCells(SMALL_BIZ_CM, "counts");
    expect(cells[0][0].role).toBe("TN");
    expect(cells[0][0].count).toBe(15);
    expect(cells[0][1].role).toBe("FP");
    expect(cells[0][1].count).toBe(62);
    expect(cells[1][0].role).toBe("FN");
    expect(cells[1][0].count).toBe(96);
    expect(cells[1][1].role).toBe("TP");
    expect(cells[1][1].count).toBe(7);

    render(
      <ConfusionMatrix
        currentMatrix={ZERO_ROW_CM}
        referenceMatrix={SMALL_BIZ_CM}
      />
    );

    expect(screen.getByText(/\[\[0, 0\], \[4, 6\]\]/)).toBeInTheDocument();

    // Switch to Row-Normalized % and check zero denominator row shows Unavailable
    fireEvent.click(screen.getByRole("button", { name: /Row-Normalized %/i }));
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("60.0%")).toBeInTheDocument();

    // Switch to Reference batch
    fireEvent.click(screen.getByRole("button", { name: "Reference" }));
    expect(screen.getByText(/\[\[15, 62\], \[96, 7\]\]/)).toBeInTheDocument();
  });

  it("generates distinct dark and light Plotly theme layouts", () => {
    const dark = getPlotlyThemeLayout("dark");
    const light = getPlotlyThemeLayout("light");
    expect(dark.paper_bgcolor).toBe("#161b22");
    expect(light.paper_bgcolor).toBe("#ffffff");
    expect(dark.font?.color).toBe("#f1f5f9");
    expect(light.font?.color).toBe("#0f172a");
  });
});
