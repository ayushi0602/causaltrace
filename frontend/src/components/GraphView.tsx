import type { Annotation, Data } from "plotly.js";
import Plotly from "plotly.js-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";
import { useMemo } from "react";
import type { GraphEdge, GraphNode } from "../api";

const Plot = createPlotlyComponent(Plotly);
// x position of each column; wider gaps where labels are long (symptoms, codes, causes)
const COLX = [0, 1.05, 2.1, 3.15, 4.65, 5.75, 7.05, 8.2];

// Layered layout: left-to-right follows the causal reasoning chain.
export const LAYERS: Record<string, { col: number; color: string; symbol: string }> = {
  Machine: { col: 0, color: "#1b2b55", symbol: "square" },
  Incident: { col: 0, color: "#b45309", symbol: "star" },
  Component: { col: 1, color: "#3a4f7d", symbol: "circle" },
  Sensor: { col: 2, color: "#5b6f9a", symbol: "diamond" },
  Symptom: { col: 3, color: "#c2410c", symbol: "circle" },
  ErrorCode: { col: 3, color: "#be123c", symbol: "triangle-up" },
  Failure: { col: 4, color: "#7c3aed", symbol: "circle" },
  RootCause: { col: 5, color: "#047857", symbol: "hexagon" },
  MaintenanceAction: { col: 6, color: "#0e7490", symbol: "circle" },
  Document: { col: 6, color: "#64748b", symbol: "square-open" },
};

export default function GraphView({ nodes, edges, selected, onSelect, highlight, height = 640 }: {
  nodes: GraphNode[]; edges: GraphEdge[]; selected?: string | null; onSelect?: (id: string) => void; highlight?: Set<string>; height?: number;
}) {
  const { traces, annotations } = useMemo(() => {
    const cols: Record<number, GraphNode[]> = {};
    const order = Object.keys(LAYERS);
    [...nodes].sort((a, b) => order.indexOf(a.label) - order.indexOf(b.label) || String(a.machine_id ?? "").localeCompare(String(b.machine_id ?? "")) || a.name.localeCompare(b.name))
      .forEach((n) => { const c = LAYERS[n.label]?.col ?? 7; (cols[c] ||= []).push(n); });
    const maxLen = Math.max(...Object.values(cols).map((c) => c.length), 1);
    const pos: Record<string, [number, number]> = {};
    Object.entries(cols).forEach(([c, list]) => {
      const gap = maxLen / list.length;
      list.forEach((n, i) => { pos[n.id] = [COLX[Number(c)], -(i + 0.5) * gap]; });
    });

    const neighbours = new Set<string>();
    if (selected) edges.forEach((e) => { if (e.source === selected) neighbours.add(e.target); if (e.target === selected) neighbours.add(e.source); });
    const isHot = (e: GraphEdge) => (selected && (e.source === selected || e.target === selected)) || (highlight && highlight.has(e.source) && highlight.has(e.target));

    const line = (list: GraphEdge[], color: string, width: number) => {
      const x: (number | null)[] = [], y: (number | null)[] = [];
      list.forEach((e) => { const a = pos[e.source], b = pos[e.target]; if (a && b) { x.push(a[0], b[0], null); y.push(a[1], b[1], null); } });
      return { type: "scatter", mode: "lines", x, y, hoverinfo: "skip", showlegend: false, line: { color, width } };
    };
    const t: object[] = [line(edges.filter((e) => !isHot(e)), "rgba(148,163,184,0.28)", 0.8), line(edges.filter(isHot), "#26396a", 1.8)];
    const dim = Boolean(selected || (highlight && highlight.size));
    Object.entries(LAYERS).forEach(([label, style]) => {
      const list = nodes.filter((n) => n.label === label);
      if (!list.length) return;
      const active = (n: GraphNode) => !dim || n.id === selected || neighbours.has(n.id) || (highlight?.has(n.id) ?? false);
      t.push({
        type: "scatter", mode: "markers+text", name: label,
        x: list.map((n) => pos[n.id][0]), y: list.map((n) => pos[n.id][1]),
        text: list.map((n) => (n.name.length > 26 ? n.name.slice(0, 25) + "…" : n.name)),
        textposition: "middle right", textfont: { size: 9, color: list.map((n) => (active(n) ? "#334155" : "#cbd5e1")) },
        customdata: list.map((n) => n.id),
        hovertext: list.map((n) => `<b>${n.name}</b><br>${label}${n.machine_id ? " · " + n.machine_id : ""}`), hoverinfo: "text",
        marker: { size: list.map((n) => (n.id === selected ? 16 : 10)), color: style.color, symbol: style.symbol,
          opacity: list.map((n) => (active(n) ? 1 : 0.25)), line: { color: "white", width: 1 } },
      });
    });
    const titles = ["Machines", "Components", "Sensors", "Symptoms / codes", "Failures", "Root causes", "Actions / docs"];
    const ann = titles.map((tt, i) => ({ x: COLX[i], y: 0.6, text: `<b>${tt}</b>`, showarrow: false, font: { size: 10, color: "#64748b" }, xanchor: "left" }));
    return { traces: t, annotations: ann };
  }, [nodes, edges, selected, highlight]);

  return (
    <Plot
      data={traces as Data[]}
      layout={{
        height, margin: { l: 10, r: 10, t: 10, b: 10 }, paper_bgcolor: "white", plot_bgcolor: "white", hovermode: "closest", dragmode: "pan",
        xaxis: { visible: false, range: [-0.2, 9.0] }, yaxis: { visible: false }, annotations: annotations as Partial<Annotation>[],
        legend: { orientation: "h", y: -0.02, font: { size: 11 } },
      }}
      config={{ displaylogo: false, responsive: true, scrollZoom: true, modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d"] }}
      style={{ width: "100%" }}
      useResizeHandler
      onClick={(e) => { const id = e.points?.[0]?.customdata; if (id && onSelect) onSelect(String(id)); }}
    />
  );
}
