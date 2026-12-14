"use client";

import React, { useState } from "react";
import { HelpCircle } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export const METRIC_DEFINITIONS: Record<string, string> = {
  psi: "Population Stability Index using reference quantile bins and additive smoothing. Heuristic severity guides: >= 0.10 moderate, >= 0.25 significant.",
  ks: "Two-sample Kolmogorov-Smirnov test comparing finite reference vs current empirical CDFs. P-values are sensitive to large sample sizes and approximate under ties.",
  wasserstein: "First Wasserstein (Earth Mover's) distance in raw feature units; normalized Wasserstein divides by a documented reference dispersion scale when nonzero.",
  js: "Jensen-Shannon distance (base 2 square root of JS divergence), symmetric and bounded in [0, 1].",
  bh_p: "Benjamini-Hochberg false discovery rate adjusted p-value computed across the feature-level hypothesis testing family.",
  chi2: "Pearson chi-square contingency test across union categories; suppressed when > 20% of expected frequencies fall below threshold or any expected cell < 1.",
  average_precision: "Average Precision (stepwise precision weighted by recall increments), distinct from trapezoidal PR-AUC.",
  mcc: "Matthews Correlation Coefficient in [-1, 1], informative under class imbalance.",
  ece: "Expected Calibration Error: sample-weighted mean |mean predicted probability - observed positive frequency| over fixed [0, 1] bins. Sensitive to bin count and sample size.",
  mce: "Maximum Calibration Error across populated probability bins; sensitive to sparse bins.",
  wilson_ci: "Wilson score binomial confidence interval for observed rate/accuracy; assumes representative sampling and offers no simultaneous guarantee across adaptively selected slices.",
  confidence: "Predicted-class confidence derived from supplied predictions: p for positive predictions and 1 - p for negative predictions (distinct from max(p, 1-p)).",
};

export function MetricDefinitionTooltip({
  metricKey,
  label,
  customText,
  className,
}: {
  metricKey: string;
  label?: string;
  customText?: string;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const definition = customText ?? METRIC_DEFINITIONS[metricKey];
  if (!definition) return null;

  return (
    <span className={cn("relative inline-flex items-center gap-1", className)}>
      {label ? <span>{label}</span> : null}
      <button
        type="button"
        aria-label={`Metric definition for ${label ?? metricKey}`}
        aria-expanded={open}
        title={definition}
        onClick={() => setOpen((o) => !o)}
        onBlur={() => setOpen(false)}
        className="text-[var(--text-muted)] hover:text-[var(--accent-primary)] focus-visible:outline-2 rounded-xs cursor-pointer"
      >
        <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      {open ? (
        <span
          role="tooltip"
          className="absolute left-0 top-full z-30 mt-1 w-64 rounded-md border border-[var(--border-strong)] bg-[var(--bg-elevated)] p-2.5 text-[11px] font-normal normal-case tracking-normal text-[var(--text-primary)] shadow-md"
        >
          {definition}
        </span>
      ) : null}
    </span>
  );
}
