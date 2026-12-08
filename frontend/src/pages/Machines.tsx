import { Cpu, MapPin } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import SensorCharts from "../components/SensorCharts";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, Spinner, fmtTs, useAsync } from "../components/ui";

export default function Machines() {
  const { id } = useParams();
  const nav = useNavigate();
  const list = useAsync(() => api.machines(), []);
  const selected = id ?? list.data?.[0]?.machine_id;
  const detail = useAsync(() => (selected ? api.machine(selected) : Promise.resolve(null)), [selected]);
  const series = useAsync(() => (selected ? api.sensors(selected, undefined, undefined, 600) : Promise.resolve(null)), [selected]);

  return (
    <>
      <PageHeader title="Machines" description="Registered assets, their components and sensors (from the knowledge graph), incident and maintenance history." />
      {list.error && <ErrorBox message={list.error} onRetry={list.reload} />}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {list.data?.map((m) => (
          <button key={m.machine_id} onClick={() => nav(`/machines/${m.machine_id}`)}
            className={`rounded-xl border bg-white p-4 text-left shadow-card transition hover:border-navy-300 ${selected === m.machine_id ? "border-navy-400 ring-2 ring-navy-100" : "border-slate-200"}`}>
            <div className="flex items-center justify-between"><span className="flex items-center gap-1.5 font-semibold text-navy-800"><Cpu className="h-4 w-4" />{m.machine_id}</span>
              {m.open_incidents ? <Badge tone="medium">{m.open_incidents} open</Badge> : <Badge tone="confirmed">clear</Badge>}</div>
            <div className="mt-1 text-sm text-slate-700">{m.name}</div>
            <div className="mt-0.5 text-xs text-slate-500">{m.machine_type.replace(/_/g, " ")}</div>
            <div className="mt-2 text-xs text-slate-500">{m.anomalies} anomalous readings</div>
          </button>
        ))}
      </div>

      {detail.loading && <Spinner />}
      {detail.error && <ErrorBox message={detail.error} />}
      {detail.data && (
        <div className="mt-5 grid gap-5 xl:grid-cols-3">
          <div className="space-y-5 xl:col-span-2">
            <Card title={`${detail.data.machine_id} · ${detail.data.name}`} subtitle={<span className="flex items-center gap-1"><MapPin className="h-3 w-3" />{detail.data.location} · {detail.data.stats.readings.toLocaleString()} readings, {fmtTs(detail.data.stats.first)} → {fmtTs(detail.data.stats.last)}</span>}
              actions={<Link to={`/sensors?machine=${detail.data.machine_id}`}><Button variant="secondary">Open sensor monitoring</Button></Link>}>
              {series.loading ? <Spinner /> : series.data ? <SensorCharts points={series.data.points} height={90} /> : null}
            </Card>
            <Card title="Incidents" subtitle="Detected anomaly episodes and manual investigations">
              {detail.data.incidents.length ? (
                <table className="tbl w-full"><thead><tr><th>#</th><th>Window</th><th>Severity</th><th>Status</th><th /></tr></thead>
                  <tbody>{detail.data.incidents.map((i) => (
                    <tr key={i.id}><td>{i.id}</td><td className="text-xs">{fmtTs(i.start_ts)} → {fmtTs(i.end_ts)}<div className="text-slate-500">{i.title}</div></td>
                      <td><Badge>{i.severity}</Badge></td><td><Badge>{i.status}</Badge></td>
                      <td><Link className="text-xs font-medium text-navy-600 hover:underline" to={`/investigate?incident=${i.id}`}>Investigate</Link></td></tr>))}</tbody></table>
              ) : <Empty>No incidents for this machine.</Empty>}
            </Card>
          </div>
          <div className="space-y-5">
            <Card title="Components & sensors" subtitle="Machine HAS_COMPONENT → Component HAS_SENSOR">
              <ul className="space-y-2 text-sm">
                {detail.data.components.map((c) => (
                  <li key={c.component} className="flex items-start justify-between gap-2"><span className="text-slate-700">{c.component}</span>
                    <span className="flex flex-wrap justify-end gap-1">{c.sensors.length ? c.sensors.map((s) => <Badge key={s} tone="sample">{s}</Badge>) : <span className="text-xs text-slate-400">no sensor</span>}</span></li>
                ))}
              </ul>
            </Card>
            <Card title="Recent error codes">
              <ul className="max-h-60 space-y-1.5 overflow-auto text-xs">
                {detail.data.error_events.map((e) => <li key={e.id}><span className="tabular-nums text-slate-400">{fmtTs(e.timestamp)}</span> <Badge tone={e.level === "ERROR" ? "high" : "medium"}>{e.error_code}</Badge> {e.message}</li>)}
                {!detail.data.error_events.length && <li className="text-slate-500">No error codes logged.</li>}
              </ul>
            </Card>
            <Card title="Maintenance history">
              <ul className="max-h-72 space-y-1.5 overflow-auto text-xs">
                {detail.data.maintenance.map((m) => <li key={m.id}><span className="tabular-nums text-slate-400">{m.date}</span> · <span className="text-slate-600">{m.component}</span>: {m.action} {m.source === "feedback" && <Badge tone="confirmed">feedback</Badge>}</li>)}
              </ul>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
