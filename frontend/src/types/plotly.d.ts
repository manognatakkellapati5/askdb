/// <reference types="vite/client" />

declare module "plotly.js-dist-min" {
  const Plotly: Record<string, unknown>;
  export default Plotly;
}

declare module "react-plotly.js/factory" {
  import type { ComponentType } from "react";
  import type { PlotParams } from "react-plotly.js";

  export default function createPlotlyComponent(
    plotly: Record<string, unknown>
  ): ComponentType<PlotParams>;
}
