export const UNAVAILABLE_LABEL = "Unavailable";

function isValidNumber(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function formatNumber(
  value: number | null | undefined,
  decimals = 4
): string {
  if (!isValidNumber(value)) return UNAVAILABLE_LABEL;
  return value.toFixed(decimals);
}

export function formatInteger(value: number | null | undefined): string {
  if (!isValidNumber(value)) return UNAVAILABLE_LABEL;
  return Math.round(value).toLocaleString("en-US");
}

export function formatPercent(
  value: number | null | undefined,
  options: { decimals?: number; isAlreadyPercentage?: boolean } = {}
): string {
  if (!isValidNumber(value)) return UNAVAILABLE_LABEL;
  const { decimals = 1, isAlreadyPercentage = false } = options;
  const pct = isAlreadyPercentage ? value : value * 100;
  return `${pct.toFixed(decimals)}%`;
}

export function formatPercentagePoints(
  value: number | null | undefined,
  options: { decimals?: number; signed?: boolean } = {}
): string {
  if (!isValidNumber(value)) return UNAVAILABLE_LABEL;
  const { decimals = 2, signed = true } = options;
  const prefix = signed && value > 0 ? "+" : "";
  return `${prefix}${value.toFixed(decimals)} pp`;
}

export function formatDelta(
  value: number | null | undefined,
  decimals = 4
): string {
  if (!isValidNumber(value)) return UNAVAILABLE_LABEL;
  const prefix = value > 0 ? "+" : "";
  return `${prefix}${value.toFixed(decimals)}`;
}

export function formatScientific(
  value: number | null | undefined,
  digits = 2
): string {
  if (!isValidNumber(value)) return UNAVAILABLE_LABEL;
  if (value === 0) return "0.00e+0";
  if (Math.abs(value) >= 0.001 && Math.abs(value) < 10000) {
    return value.toFixed(4);
  }
  return value.toExponential(digits);
}

export function formatTimestamp(value: string | null | undefined): string {
  if (!value) return UNAVAILABLE_LABEL;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return UNAVAILABLE_LABEL;
  return date.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}
