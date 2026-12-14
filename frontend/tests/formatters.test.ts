import { describe, expect, it } from "vitest";
import {
  UNAVAILABLE_LABEL,
  formatDelta,
  formatInteger,
  formatNumber,
  formatPercent,
  formatPercentagePoints,
  formatScientific,
  formatTimestamp,
} from "@/lib/formatters/metrics";

describe("metric formatters", () => {
  it("preserves null, undefined, and NaN as Unavailable", () => {
    expect(formatNumber(null)).toBe(UNAVAILABLE_LABEL);
    expect(formatNumber(undefined)).toBe(UNAVAILABLE_LABEL);
    expect(formatNumber(Number.NaN)).toBe(UNAVAILABLE_LABEL);
    expect(formatPercent(null)).toBe(UNAVAILABLE_LABEL);
    expect(formatPercentagePoints(undefined)).toBe(UNAVAILABLE_LABEL);
    expect(formatDelta(Number.POSITIVE_INFINITY)).toBe(UNAVAILABLE_LABEL);
    expect(formatTimestamp(null)).toBe(UNAVAILABLE_LABEL);
  });

  it("formats numbers, percentages, percentage points, deltas, and scientific notation", () => {
    expect(formatNumber(0.7196, 4)).toBe("0.7196");
    expect(formatInteger(5000)).toBe("5,000");
    expect(formatPercent(0.5135, { decimals: 2 })).toBe("51.35%");
    expect(formatPercent(35.0, { decimals: 1, isAlreadyPercentage: true })).toBe("35.0%");
    expect(formatPercentagePoints(-6.25)).toBe("-6.25 pp");
    expect(formatPercentagePoints(3.5)).toBe("+3.50 pp");
    expect(formatDelta(-0.2061)).toBe("-0.2061");
    expect(formatDelta(0.12)).toBe("+0.1200");
    expect(formatScientific(1.75e-135)).toBe("1.75e-135");
    expect(formatTimestamp("2026-05-01T12:00:00Z")).toBe("2026-05-01 12:00:00 UTC");
  });
});
