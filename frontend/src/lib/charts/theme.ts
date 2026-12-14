import type { PlotlyConfig, PlotlyLayout } from "plotly.js-dist-min";
import type { Theme } from "@/providers/ThemeProvider";

export function getChartPalette(theme: Theme) {
  if (theme === "light") {
    return {
      paper: "#ffffff",
      plot: "#ffffff",
      text: "#0f172a",
      textSecondary: "#475569",
      grid: "#e2e8f0",
      border: "#cbd5e1",
      reference: "#475569",
      currentSeries: "#0d9488",
      healthy: "#15803d",
      warning: "#b45309",
      high: "#c2410c",
      critical: "#b91c1c",
      unavailable: "#64748b",
      hoverBg: "#f8fafc",
    };
  }
  return {
    paper: "#161b22",
    plot: "#161b22",
    text: "#f1f5f9",
    textSecondary: "#94a3b8",
    grid: "#30363d",
    border: "#30363d",
    reference: "#94a3b8",
    currentSeries: "#2dd4bf",
    healthy: "#22c55e",
    warning: "#f59e0b",
    high: "#f97316",
    critical: "#ef4444",
    unavailable: "#64748b",
    hoverBg: "#1c2430",
  };
}

export function getPlotlyThemeLayout(
  theme: Theme,
  overrides: Partial<PlotlyLayout> = {}
): PlotlyLayout {
  const colors = getChartPalette(theme);
  const { margin, hoverlabel, legend, xaxis, yaxis, ...restOverrides } = overrides;

  return {
    autosize: true,
    paper_bgcolor: colors.paper,
    plot_bgcolor: colors.plot,
    font: {
      family:
        'ui-monospace, "SFMono-Regular", "JetBrains Mono", Menlo, Monaco, Consolas, monospace',
      size: 11,
      color: colors.text,
    },
    ...restOverrides,
    margin: { l: 52, r: 20, t: 28, b: 52, ...margin },
    hoverlabel: {
      bgcolor: colors.hoverBg,
      bordercolor: colors.border,
      font: { color: colors.text, size: 11 },
      ...hoverlabel,
    },
    legend: {
      orientation: "h",
      yanchor: "bottom",
      y: 1.02,
      xanchor: "right",
      x: 1,
      font: { color: colors.textSecondary, size: 11 },
      ...legend,
    },
    xaxis: {
      automargin: true,
      gridcolor: colors.grid,
      zerolinecolor: colors.border,
      linecolor: colors.border,
      tickfont: { color: colors.textSecondary, size: 10 },
      ...xaxis,
      title: {
        font: { color: colors.textSecondary, size: 11 },
        ...(typeof xaxis?.title === "string"
          ? { text: xaxis.title }
          : typeof xaxis?.title === "object" && xaxis.title !== null
            ? xaxis.title
            : {}),
      },
    },
    yaxis: {
      automargin: true,
      gridcolor: colors.grid,
      zerolinecolor: colors.border,
      linecolor: colors.border,
      tickfont: { color: colors.textSecondary, size: 10 },
      ...yaxis,
      title: {
        font: { color: colors.textSecondary, size: 11 },
        ...(typeof yaxis?.title === "string"
          ? { text: yaxis.title }
          : typeof yaxis?.title === "object" && yaxis.title !== null
            ? yaxis.title
            : {}),
      },
    },
  };
}

export const BASE_PLOTLY_CONFIG: PlotlyConfig = {
  responsive: true,
  displayModeBar: "hover",
  displaylogo: false,
  modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
};
