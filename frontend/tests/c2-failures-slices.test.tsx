import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ConfidenceIntervalDisplay } from "@/components/charts/ConfidenceIntervalDisplay";
import { sortSlicesByCriterion } from "@/lib/analytics/helpers";
import type {
  RankedSlice,
  SliceEvaluationResult,
  SliceRankingCriterion,
} from "@/lib/schemas/api";

function makeSliceEval(
  sliceId: string,
  name: string,
  opts: {
    support?: SliceEvaluationResult["support_status"];
    refAcc?: number | null;
    curAcc?: number | null;
    refF1?: number | null;
    curF1?: number | null;
    overallGap?: number | null;
    compGap?: number | null;
    errContrib?: number | null;
    hcLabeled?: number;
    hcWrong?: number;
    curTotal?: number;
    curLabeled?: number;
  } = {}
): SliceEvaluationResult {
  const hcLabeled = opts.hcLabeled ?? 20;
  const hcWrong = opts.hcWrong ?? 2;
  const curTotal = opts.curTotal ?? 180;
  const curLabeled = opts.curLabeled ?? 180;
  return {
    slice_def: {
      slice_id: sliceId,
      name,
      feature_names: ["loan_purpose"],
      conditions: [
        {
          feature_name: "loan_purpose",
          operator: "eq",
          value: name,
          include_lower: true,
          include_upper: false,
          lower_open: false,
          upper_open: false,
        },
      ],
      origin: "automatic",
      boundary_semantics: "exact",
    },
    support_status: opts.support ?? "supported",
    reference_total_records: 500,
    current_total_records: curTotal,
    reference_labeled_records: 500,
    current_labeled_records: curLabeled,
    reference_label_coverage_pct: 100,
    current_label_coverage_pct: 100,
    population_shift: {
      reference_share: 0.1,
      current_share: 0.09,
      share_diff_pp: -1.0,
      relative_change: -0.1,
      is_new_segment: false,
      is_disappeared_segment: false,
    },
    reference_performance:
      opts.refAcc !== undefined
        ? {
            status: "available",
            total_count: 500,
            eligible_count: 500,
            label_coverage_pct: 100,
            accuracy: opts.refAcc,
            f1_score: opts.refF1 ?? 0.5,
            unavailable_reasons: {},
            warnings: [],
          }
        : null,
    current_performance:
      opts.curAcc !== undefined
        ? {
            status: "available",
            total_count: 180,
            eligible_count: 180,
            label_coverage_pct: 100,
            accuracy: opts.curAcc,
            f1_score: opts.curF1 ?? 0.4,
            unavailable_reasons: {},
            warnings: [],
          }
        : null,
    overall_accuracy_gap: opts.overallGap ?? null,
    complement_accuracy_gap: opts.compGap ?? null,
    error_contribution_share: opts.errContrib ?? null,
    current_silent_failures: {
      status: "available",
      confidence_threshold: 0.9,
      total_records: 180,
      labeled_eligible_records: 180,
      high_confidence_labeled_records: hcLabeled,
      high_confidence_incorrect_count: hcWrong,
      high_confidence_error_rate: hcLabeled > 0 ? hcWrong / hcLabeled : null,
      false_positive_count: hcWrong,
      false_negative_count: 0,
      top_failures: [],
      failure_records_truncated: false,
      omitted_failure_record_count: 0,
      warnings: [],
    },
    warnings: [],
    limitations: [],
  };
}

describe("Subphase C2: Slice Ranking Eligibility & Confidence Interval Visualization", () => {
  it("enforces support eligibility and ranks negative performance gaps accurately across all 8 criteria", () => {
    const weakSlice = makeSliceEval("s_weak", "small_business", {
      support: "supported",
      refAcc: 0.703125,
      curAcc: 0.122222,
      refF1: 0.65,
      curF1: 0.11,
      overallGap: -0.546278,
      compGap: -0.600305,
      errContrib: 0.2383,
      hcLabeled: 60,
      hcWrong: 36,
    });
    const healthySlice = makeSliceEval("s_ok", "home_improvement", {
      support: "supported",
      refAcc: 0.72,
      curAcc: 0.75,
      refF1: 0.6,
      curF1: 0.62,
      overallGap: 0.0815,
      compGap: 0.09,
      errContrib: 0.08,
      hcLabeled: 55,
      hcWrong: 2,
    });
    // Populate 2x2 confusion matrix counts above min_class_observations (10)
    weakSlice.current_confusion_matrix = {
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
    healthySlice.current_confusion_matrix = {
      labels: [0, 1],
      eligible_count: 180,
      tn: 100,
      fp: 15,
      fn: 30,
      tp: 35,
      raw_matrix: [
        [100, 15],
        [30, 35],
      ],
      normalized_matrix: [
        [100 / 115, 15 / 115],
        [30 / 65, 35 / 65],
      ],
    };
    const unsupportedTiny = makeSliceEval("s_tiny", "tiny_segment", {
      support: "insufficient_current_support",
      refAcc: 0.8,
      curAcc: 0.0,
      overallGap: -0.66,
      compGap: -0.67,
      errContrib: 0.01,
      hcLabeled: 0,
      hcWrong: 0,
      curTotal: 15,
      curLabeled: 15,
    });

    const evals = [healthySlice, unsupportedTiny, weakSlice];
    const backendRanked: RankedSlice[] = [
      {
        rank: 1,
        slice_id: "s_weak",
        slice_name: "small_business",
        criterion: "largest_overall_accuracy_gap",
        score: -0.546278,
        reason: "Trailing overall batch",
        evaluation: weakSlice,
      },
    ];

    const criteria: SliceRankingCriterion[] = [
      "lowest_accuracy",
      "lowest_f1",
      "largest_accuracy_drop",
      "largest_f1_drop",
      "largest_overall_accuracy_gap",
      "largest_complement_accuracy_gap",
      "highest_hc_error_rate",
      "highest_error_contribution",
    ];

    for (const c of criteria) {
      const { entries } = sortSlicesByCriterion(
        evals,
        c,
        backendRanked,
        "largest_overall_accuracy_gap"
      );
      expect(entries[0].evaluation.slice_def.slice_id).toBe("s_weak");
      expect(entries[0].eligible).toBe(true);
      const tinyRow = entries.find(
        (e) => e.evaluation.slice_def.slice_id === "s_tiny"
      );
      expect(tinyRow?.eligible).toBe(false);
      expect(tinyRow?.rank).toBeNull();
    }

    // Backend parity: highest_hc_error_rate requires hcLabeled >= min_labeled_slice_records (50)
    const sparseHcSlice = makeSliceEval("s_sparse_hc", "sparse_hc", {
      support: "supported",
      curAcc: 0.4,
      hcLabeled: 30,
      hcWrong: 25,
      curTotal: 180,
      curLabeled: 180,
    });
    const { entries: hcEntries } = sortSlicesByCriterion(
      [sparseHcSlice, weakSlice],
      "highest_hc_error_rate",
      backendRanked,
      "largest_overall_accuracy_gap"
    );
    expect(hcEntries[0].evaluation.slice_def.slice_id).toBe("s_weak");
    expect(hcEntries[0].eligible).toBe(true);
    const sparseHcRow = hcEntries.find(
      (e) => e.evaluation.slice_def.slice_id === "s_sparse_hc"
    );
    expect(sparseHcRow?.eligible).toBe(false);
    expect(sparseHcRow?.rank).toBeNull();
  });

  it("renders Wilson confidence intervals accurately and displays Unavailable when missing", () => {
    render(
      <>
        <ConfidenceIntervalDisplay
          label="Slice Wilson Accuracy"
          interval={{
            estimate: 0.122222,
            lower: 0.082115,
            upper: 0.178117,
            n: 180,
            confidence_level: 0.95,
          }}
        />
        <ConfidenceIntervalDisplay label="Missing CI" interval={null} />
      </>
    );

    expect(screen.getByText("12.22%")).toBeInTheDocument();
    expect(screen.getByText("[8.21%, 17.81%]")).toBeInTheDocument();
    expect(screen.getByText(/95% Wilson CI · n=180/)).toBeInTheDocument();
    expect(screen.getByText("Unavailable")).toBeInTheDocument();
  });
});
