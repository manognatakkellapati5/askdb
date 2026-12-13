import Plotly from "plotly.js-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";
import type { Data, Layout } from "plotly.js";
import { CellValue, ChartRecommendation } from "../types/api";

const Plot = createPlotlyComponent(Plotly);

interface ChartPanelProps {
  chart: ChartRecommendation;
  rows: Record<string, CellValue>[];
}

const AURORA_COLORS = ["#6C63FF", "#2DD4BF", "#818CF8", "#14B8A6", "#A5B4FC", "#5EEAD4"];

function formatKpiValue(value: number | null, rows: Record<string, CellValue>[], col: string | null) {
  const raw = value ?? (col && rows[0] ? rows[0][col] : null);
  if (typeof raw !== "number") return String(raw ?? "—");
  return Number.isInteger(raw)
    ? raw.toLocaleString()
    : raw.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export function ChartPanel({ chart, rows }: ChartPanelProps) {
  if (chart.chart_type === "table" || rows.length === 0) {
    return null;
  }

  if (chart.chart_type === "kpi") {
    const label = (chart.y_column ?? "Metric").replace(/_/g, " ");
    return (
      <div className="aurora-glass-card rounded-2xl p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-[#6C63FF]">
              Key Metric
            </p>
            <p className="mt-1 text-sm font-medium capitalize text-slate-500">{label}</p>
            <p className="mt-3 text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
              {formatKpiValue(chart.value, rows, chart.y_column)}
            </p>
            {chart.title && <p className="mt-2 text-xs text-slate-500">{chart.title}</p>}
          </div>
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#6C63FF]/15 to-[#2DD4BF]/20 text-[#6C63FF]">
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className="h-6 w-6"
            >
              <path d="M3 3v18h18" strokeLinecap="round" strokeLinejoin="round" />
              <path d="m7 14 4-4 4 3 5-6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
        </div>
      </div>
    );
  }

  const xCol = chart.x_column;
  const yCol = chart.y_column;
  if (!xCol || !yCol) return null;

  const xValues = rows.map((row) => row[xCol] ?? null);
  const yValues = rows.map((row) => {
    const val = row[yCol];
    return typeof val === "number" ? val : null;
  });

  let data: Data[];
  if (chart.chart_type === "pie") {
    data = [
      {
        type: "pie",
        labels: xValues.map((v) => String(v ?? "Unknown")),
        values: yValues.map((v) => v ?? 0),
        hole: 0.42,
        marker: { colors: AURORA_COLORS },
        textinfo: "label+percent",
      },
    ];
  } else if (chart.chart_type === "line") {
    data = [
      {
        type: "scatter",
        mode: "lines+markers",
        x: xValues as (string | number | null)[],
        y: yValues,
        line: { color: "#6C63FF", width: 3, shape: "spline" },
        marker: { color: "#2DD4BF", size: 7, line: { color: "#FFFFFF", width: 1.5 } },
        fill: "tozeroy",
        fillcolor: "rgba(108, 99, 255, 0.08)",
      },
    ];
  } else if (chart.chart_type === "scatter") {
    data = [
      {
        type: "scatter",
        mode: "markers",
        x: xValues as (string | number | null)[],
        y: yValues,
        marker: {
          color: "#2DD4BF",
          size: 10,
          opacity: 0.85,
          line: { color: "#6C63FF", width: 1.5 },
        },
      },
    ];
  } else {
    data = [
      {
        type: "bar",
        x: xValues as (string | number | null)[],
        y: yValues,
        marker: {
          color: xValues.map((_, idx) => (idx % 2 === 0 ? "#6C63FF" : "#2DD4BF")),
          opacity: 0.9,
        },
      },
    ];
  }

  const layout: Partial<Layout> = {
    autosize: true,
    height: 360,
    margin: { l: 56, r: 24, t: 24, b: 64 },
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(255,255,255,0.45)",
    font: {
      family: "Inter, ui-sans-serif, system-ui, sans-serif",
      color: "#334155",
      size: 12,
    },
    xaxis:
      chart.chart_type === "pie"
        ? undefined
        : {
            title: { text: xCol },
            gridcolor: "rgba(148, 163, 184, 0.16)",
            zeroline: false,
            automargin: true,
          },
    yaxis:
      chart.chart_type === "pie"
        ? undefined
        : {
            title: { text: yCol },
            gridcolor: "rgba(148, 163, 184, 0.16)",
            zeroline: false,
            automargin: true,
          },
    showlegend: chart.chart_type === "pie",
  };

  return (
    <div className="aurora-glass-card rounded-2xl p-5">
      <div className="mb-2 flex items-center justify-between gap-3">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[#6C63FF]">
            {chart.chart_type} visualization
          </span>
          {chart.title && (
            <h2 className="mt-0.5 text-sm font-semibold text-slate-800 sm:text-base">
              {chart.title}
            </h2>
          )}
        </div>
        <span className="rounded-full bg-[#2DD4BF]/15 px-2.5 py-0.5 text-xs font-medium text-teal-700">
          {xCol} vs {yCol}
        </span>
      </div>

      <div className="w-full">
        <Plot
          data={data}
          layout={layout}
          config={{ responsive: true, displaylogo: false }}
          useResizeHandler
          style={{ width: "100%", height: "360px" }}
        />
      </div>
    </div>
  );
}
