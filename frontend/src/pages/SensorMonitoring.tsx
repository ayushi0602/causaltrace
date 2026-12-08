import { Play } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type SensorPoint } from "../api";
import SensorCharts, { ContributionBars, SENSOR_META } from "../components/SensorCharts";
import { Badge, Button, Card, Empty, ErrorBox, Input, Notice, PageHeader, Select, Spinner, fmtTs, useAsync } from "../components/ui";

export default function SensorMonitoring() {
  const [params, setParams] = useSearchParams();
  const machines = useAsync(() => api.machines(), []);
  const machine = params.get("machine") ?? machines.data?.[0]?.machine_id ?? "";
  const [start, setStart] = useState("2026-11-01");
  const [end, setEnd] = useState("2026-11-30");
  const [sensors, setSensors] = useState<string[]>(Object.keys(SENSOR_META));
  const [picked, setPicked] = useState<SensorPoint | null>(null);
  const [running, setRunning] = useState(false);
  const [runMsg, setRunMsg] = useState<string | null>(null);
  const series = useAsync(() => (machine ? api.sensors(machine, start, end, 1500) : Promise.resolve(null)), [machine, start, end]);
  const episodes = useAsync(() => (machine ? api.episodes(machine) : Promise.resolve([])), [machine]);
  useEffect(() => setPicked(null), [machine]);

  const rerun = async () => {
    setRunning(true); setRunMsg(null);
    try {
      const r = await api.runAnomalies(machine);
      const x = r.results[0];
      setRunMsg(`Isolation Forest re-fitted on ${x.readings} readings: ${x.anomalies} flagged, ${x.incidents_created ?? 0} new incident(s).`);
      series.reload(); episodes.reload();
    } catch (e) { setRunMsg((e as Error).message); } finally { setRunning(false); }
  };

  return (
    <>
      <PageHeader title="Sensor Monitoring" description="Sensor history with Isolation Forest anomaly flags, per-reading parameter contributions and detected anomaly episodes."
        actions={<Button onClick={rerun} disabled={!machine || running}><Play className="h-4 w-4" />{running ? "Running…" : "Run anomaly detection"}</Button>} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select label="Machine" value={machine} onChange={(e) => setParams({ machine: e.target.value })}>
          {machines.data?.map((m) => <option key={m.machine_id} value={m.machine_id}>{m.machine_id} · {m.name}</option>)}
        </Select>
        <Input label="From" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
        <Input label="To" type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        <div className="flex flex-wrap gap-2 pb-1">
          {Object.entries(SENSOR_META).map(([k, m]) => (
            <label key={k} className="flex items-center gap-1 text-xs text-slate-600">
              <input type="checkbox" checked={sensors.includes(k)} onChange={(e) => setSensors(e.target.checked ? [...sensors, k] : sensors.filter((s) => s !== k))} />{m.label}
            </label>
          ))}
        </div>
      </div>
      {runMsg && <div className="mb-4"><Notice>{runMsg}</Notice></div>}
      <div className="grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Sensor history" subtitle={series.data ? `${series.data.total_points} readings (showing ${series.data.returned_points}; every ${series.data.downsample_step}. point plus all anomalies)` : undefined}>
          {series.loading ? <Spinner /> : series.error ? <ErrorBox message={series.error} /> : series.data?.points.length ? (
            <SensorCharts points={series.data.points} sensors={sensors} onSelect={setPicked} />
          ) : <Empty>No readings in this range.</Empty>}
        </Card>
        <div className="space-y-5">
          <Card title="Selected reading" subtitle="Click any chart">
            {picked ? (
              <div className="space-y-3 text-sm">
                <div className="flex items-center justify-between"><span className="font-medium">{fmtTs(picked.timestamp)}</span>{picked.is_anomaly ? <Badge tone="high">anomalous</Badge> : <Badge tone="confirmed">normal</Badge>}</div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  {Object.entries(SENSOR_META).map(([k, m]) => <div key={k}><span className="text-slate-500">{m.label}</span><div className="font-medium tabular-nums">{(picked as unknown as Record<string, number | null>)[k]?.toFixed(2) ?? "missing"} {m.unit}</div></div>)}
                  <div><span className="text-slate-500">Anomaly score</span><div className="font-medium tabular-nums">{picked.score?.toFixed(3) ?? "–"}</div></div>
                </div>
                {picked.contributions ? <ContributionBars contributions={picked.contributions} /> : <p className="text-xs text-slate-500">Contributions are shown for anomalous readings.</p>}
              </div>
            ) : <Empty>No reading selected.</Empty>}
          </Card>
          <Card title="Anomaly episodes" subtitle="Runs of flagged readings lasting at least 1 hour">
            {episodes.loading ? <Spinner /> : episodes.data?.length ? (
              <ul className="space-y-3">
                {episodes.data.map((e) => (
                  <li key={e.start} className="rounded-lg border border-slate-200 p-3 text-xs">
                    <div className="flex items-center justify-between"><span className="font-medium text-slate-800">{fmtTs(e.start)} → {fmtTs(e.end).slice(11)}</span><Badge>{e.severity}</Badge></div>
                    <div className="mt-1 text-slate-500">{e.points} readings · peak score {e.peak_score.toFixed(3)}</div>
                    <div className="mt-1">Top parameters: <b>{e.top_parameters.join(", ")}</b></div>
                    <div className="mt-2 flex gap-3">
                      <button className="font-medium text-navy-600 hover:underline" onClick={() => { setStart(e.start.slice(0, 10)); setEnd(e.end.slice(0, 10)); }}>Zoom to day</button>
                      <Link className="font-medium text-navy-600 hover:underline" to={`/investigate?machine=${machine}&start=${encodeURIComponent(e.start)}&end=${encodeURIComponent(e.end)}`}>Investigate</Link>
                    </div>
                  </li>
                ))}
              </ul>
            ) : <Empty>No episodes detected.</Empty>}
          </Card>
          <Notice>Isolation Forest is unsupervised. Flags mean “unusual for this machine”, not “failure”. Detection quality was measured only on synthetic data (see README).</Notice>
        </div>
      </div>
    </>
  );
}
