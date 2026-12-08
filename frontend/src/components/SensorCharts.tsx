import { Area, AreaChart, CartesianGrid, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { SensorPoint } from "../api";

export const SENSOR_META: Record<string, { label: string; unit: string; color: string }> = {
  temperature: { label: "Temperature", unit: "°C", color: "#b4543a" },
  pressure: { label: "Pressure", unit: "bar", color: "#3a6ea5" },
  vibration: { label: "Vibration", unit: "mm/s", color: "#6b5ca5" },
  speed: { label: "Speed", unit: "rpm", color: "#2f7d6d" },
};
const SENSORS = Object.keys(SENSOR_META) as (keyof typeof SENSOR_META)[];
const tick = (t: string) => (t ? t.slice(5, 16) : "");

function AnomalyDot(props: { cx?: number; cy?: number; payload?: SensorPoint }) {
  const { cx, cy, payload } = props;
  if (!payload?.is_anomaly || cx === undefined || cy === undefined) return <g />;
  return <circle cx={cx} cy={cy} r={2.6} fill="#e11d48" stroke="white" strokeWidth={0.6} />;
}

export default function SensorCharts({ points, highlight, onSelect, sensors = SENSORS as string[], height = 130 }: {
  points: SensorPoint[]; highlight?: { start: string; end: string }; onSelect?: (p: SensorPoint) => void; sensors?: string[]; height?: number;
}) {
  const click = (e: { activePayload?: { payload: SensorPoint }[] } | null) => {
    const p = e?.activePayload?.[0]?.payload;
    if (p && onSelect) onSelect(p);
  };
  const hl = highlight ? { x1: highlight.start, x2: highlight.end } : null;
  return (
    <div className="space-y-3">
      {sensors.map((s) => {
        const m = SENSOR_META[s];
        return (
          <div key={s}>
            <div className="mb-1 flex items-baseline justify-between text-xs">
              <span className="font-medium text-slate-700">{m.label} <span className="text-slate-400">({m.unit})</span></span>
            </div>
            <ResponsiveContainer width="100%" height={height}>
              <LineChart data={points} syncId="sensors" onClick={click} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="#eef1f5" vertical={false} />
                <XAxis dataKey="timestamp" tickFormatter={tick} tick={{ fontSize: 10, fill: "#94a3b8" }} minTickGap={60} />
                <YAxis width={48} tick={{ fontSize: 10, fill: "#94a3b8" }} domain={["auto", "auto"]} />
                <Tooltip labelFormatter={(l) => String(l)} formatter={(v: number) => [v?.toFixed?.(2) ?? v, m.label]} contentStyle={{ fontSize: 12 }} />
                {hl && <ReferenceArea x1={hl.x1} x2={hl.x2} fill="#c5d0e6" fillOpacity={0.35} ifOverflow="extendDomain" />}
                <Line type="monotone" dataKey={s} stroke={m.color} strokeWidth={1.3} dot={<AnomalyDot />} isAnimationActive={false} connectNulls={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        );
      })}
      <div>
        <div className="mb-1 text-xs font-medium text-slate-700">Isolation Forest anomaly score <span className="text-slate-400">(&gt; 0 = flagged)</span></div>
        <ResponsiveContainer width="100%" height={110}>
          <AreaChart data={points} syncId="sensors" onClick={click} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#eef1f5" vertical={false} />
            <XAxis dataKey="timestamp" tickFormatter={tick} tick={{ fontSize: 10, fill: "#94a3b8" }} minTickGap={60} />
            <YAxis width={48} tick={{ fontSize: 10, fill: "#94a3b8" }} />
            <Tooltip formatter={(v: number) => [v?.toFixed?.(3) ?? v, "score"]} contentStyle={{ fontSize: 12 }} />
            {hl && <ReferenceArea x1={hl.x1} x2={hl.x2} fill="#c5d0e6" fillOpacity={0.35} ifOverflow="extendDomain" />}
            <ReferenceLine y={0} stroke="#e11d48" strokeDasharray="4 3" />
            <Area type="monotone" dataKey="score" stroke="#26396a" fill="#c5d0e6" fillOpacity={0.5} isAnimationActive={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <p className="text-[11px] text-slate-500">Red dots mark readings flagged by Isolation Forest. Click a point to see which parameters contributed.</p>
    </div>
  );
}

export const FEATURE_LABEL: Record<string, string> = {
  temperature: "Temperature", pressure: "Pressure level", vibration: "Vibration", speed: "Speed",
  pressure_rstd: "Pressure fluctuation", speed_rstd: "Speed oscillation",
};

export function ContributionBars({ contributions }: { contributions: Record<string, number> }) {
  const items = Object.entries(contributions).sort((a, b) => b[1] - a[1]);
  return (
    <div className="space-y-1.5">
      {items.map(([k, v]) => (
        <div key={k} className="grid grid-cols-[130px_1fr_44px] items-center gap-2 text-xs">
          <span className="text-slate-600">{FEATURE_LABEL[k] ?? k}</span>
          <div className="h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-rose-400" style={{ width: `${v * 100}%` }} /></div>
          <span className="text-right tabular-nums text-slate-700">{(v * 100).toFixed(0)}%</span>
        </div>
      ))}
      <p className="pt-1 text-[11px] text-slate-500">Share of the total robust deviation (|z|) per parameter. A simple explainable attribution, not SHAP values.</p>
    </div>
  );
}
