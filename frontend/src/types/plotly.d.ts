declare module "plotly.js-dist-min" {
  export interface PlotlyTrace {
    type?: string;
    mode?: string;
    name?: string;
    x?: Array<string | number | null>;
    y?: Array<string | number | null>;
    z?: Array<Array<number | null>>;
    text?: Array<string> | Array<Array<string>>;
    texttemplate?: string;
    textposition?: string;
    customdata?: Array<unknown>;
    hovertemplate?: string;
    hoverinfo?: string;
    orientation?: "v" | "h";
    marker?: Record<string, unknown>;
    line?: Record<string, unknown>;
    error_x?: Record<string, unknown>;
    error_y?: Record<string, unknown>;
    fill?: string;
    fillcolor?: string;
    colorscale?: Array<[number, string]> | string;
    showscale?: boolean;
    zmin?: number;
    zmax?: number;
    [key: string]: unknown;
  }

  export interface PlotlyLayout {
    title?: string | Record<string, unknown>;
    barmode?: "stack" | "group" | "overlay" | "relative";
    bargap?: number;
    xaxis?: Record<string, unknown>;
    yaxis?: Record<string, unknown>;
    legend?: Record<string, unknown>;
    margin?: { l?: number; r?: number; t?: number; b?: number; pad?: number };
    paper_bgcolor?: string;
    plot_bgcolor?: string;
    font?: { family?: string; size?: number; color?: string };
    hoverlabel?: Record<string, unknown>;
    shapes?: Array<Record<string, unknown>>;
    annotations?: Array<Record<string, unknown>>;
    height?: number;
    autosize?: boolean;
    showlegend?: boolean;
    [key: string]: unknown;
  }

  export interface PlotlyConfig {
    responsive?: boolean;
    displayModeBar?: boolean | "hover";
    displaylogo?: boolean;
    modeBarButtonsToRemove?: string[];
    [key: string]: unknown;
  }

  const Plotly: {
    react: (
      root: HTMLElement,
      data: PlotlyTrace[],
      layout?: PlotlyLayout,
      config?: PlotlyConfig
    ) => Promise<HTMLElement>;
    purge: (root: HTMLElement) => void;
    Plots: {
      resize: (root: HTMLElement) => void;
    };
  };

  export default Plotly;
}
