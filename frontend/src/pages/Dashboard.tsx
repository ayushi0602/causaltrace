import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { Badge, Card, Empty, ErrorBox, Notice, PageHeader, Spinner, Stat, fmtTs, useAsync } from "../components/ui";

const MACHINE_COLORS = ["#1b2b55", "#3a6ea5", "#b4543a", "#2f7d6d", "#6b5ca5", "#94a3b8"];

export default function Dashboard() {
  const { data, error, loading, reload } = useAsync(() => api.dashboard(), []);
  if (loading && !data) return <Spinner />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return null;
  const t = data.totals;
  const machineIds = data.machines.map((m) => m.machine_id);
  const outcomes = [
    { name: "Confirmed", value: data.review_outcomes.confirmed, color: "#047857" },
    { name: "Rejected", value: data.review_outcomes.rejected, color: "#be123c" },
    { name: "Awaiting review", value: data.review_outcomes.awaiting_review, color: "#d97706" },
  ];
  return (
    <>
      <PageHeader title="Dashboard" description="Plant-wide overview of sensor anomalies, incidents and diagnoses. Sample data is synthetic and labelled as such." />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Machines" value={t.machines} hint={`${t.readings.toLocaleString()} sensor readings`} />
        <Stat label="Anomalous readings" value={t.anomalies} hint="Isolation Forest flags" tone="warn" />
        <Stat label="Incidents" value={t.incidents} hint={`${data.incident_status.open ?? 0} open`} />
        <Stat label="Investigations" value={t.investigations} hint={`${data.review_outcomes.awaiting_review} awaiting review`} />
        <Stat label="Reviewed" value={t.reviews} hint={`${data.review_outcomes.confirmed} confirmed`} tone="good" />
        <Stat label="Documents" value={t.documents} hint={`${t.error_events} error-code log events`} />
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Anomalous readings per day" subtitle="Per machine, from the latest Isolation Forest run">
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={data.anomalies_per_day} margin={{ right: 10 }}>
              <CartesianGrid stroke="#eef1f5" vertical={false} />
              <XAxis dataKey="day" tickFormatter={(d: string) => d.slice(5)} tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} width={30} />
              <Tooltip contentStyle={{ fontSize: 12 }} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {machineIds.map((m, i) => <Line key={m} type="monotone" dataKey={m} stroke={MACHINE_COLORS[i % MACHINE_COLORS.length]} dot={false} strokeWidth={1.6} isAnimationActive={false} />)}
            </LineChart>
          </ResponsiveContainer>
        </Card>
        <Card title="Diagnosis outcomes" subtitle="Human review of investigations">
          {t.investigations ? (
            <ResponsiveContainer width="100%" height={260}>
              <PieChart>
                <Pie data={outcomes} dataKey="value" nameKey="name" innerRadius={55} outerRadius={85} paddingAngle={2}>
                  {outcomes.map((o) => <Cell key={o.name} fill={o.color} />)}
                </Pie>
                <Tooltip contentStyle={{ fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
              </PieChart>
            </ResponsiveContainer>
          ) : <Empty>No investigations yet. <Link className="text-navy-600 underline" to="/investigate">Start one</Link>.</Empty>}
        </Card>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Card title="Most frequent suggested causes" subtitle="Top cause of each investigation (unconfirmed unless reviewed)">
          {data.suggested_causes.length ? (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={data.suggested_causes} layout="vertical" margin={{ left: 10 }}>
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 10 }} />
                <YAxis type="category" dataKey="label" width={150} tick={{ fontSize: 11 }} />
                <Tooltip contentStyle={{ fontSize: 12 }} />
                <Bar dataKey="count" fill="#3a4f7d" barSize={14} />
              </BarChart>
            </ResponsiveContainer>
          ) : <Empty>No investigations yet.</Empty>}
          {data.confirmed_causes.length > 0 && <p className="mt-2 text-xs text-slate-500">Confirmed by engineers: {data.confirmed_causes.map((c) => `${c.label} (${c.count})`).join(", ")}</p>}
        </Card>
        <Card title="Machine status" subtitle="Open = detected or investigated, not yet reviewed">
          <table className="tbl w-full">
            <thead><tr><th>Machine</th><th>Anomalies</th><th>Open</th></tr></thead>
            <tbody>{data.machines.map((m) => (
              <tr key={m.machine_id}>
                <td><Link to={`/machines/${m.machine_id}`} className="font-medium text-navy-700 hover:underline">{m.machine_id}</Link><div className="text-xs text-slate-500">{m.name}</div></td>
                <td className="tabular-nums">{m.anomalies}</td>
                <td>{m.open_incidents ? <Badge tone="medium">{m.open_incidents} open</Badge> : <Badge tone="confirmed">clear</Badge>}</td>
              </tr>))}</tbody>
          </table>
        </Card>
        <Card title="Recent incidents" actions={<Link to="/investigate" className="text-xs font-medium text-navy-600 hover:underline">Investigate →</Link>}>
          <ul className="space-y-2.5">
            {data.recent_incidents.map((i) => (
              <li key={i.id} className="flex items-start justify-between gap-2 text-sm">
                <div><div className="font-medium text-slate-800">#{i.id} {i.title}</div><div className="text-xs text-slate-500">{fmtTs(i.start_ts)} · {i.anomaly_count} anomalous readings</div></div>
                <div className="flex flex-col items-end gap-1"><Badge>{i.severity}</Badge><Badge>{i.status}</Badge></div>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Recent maintenance" subtitle="From maintenance logs and engineer feedback">
          <table className="tbl w-full">
            <thead><tr><th>Date</th><th>Machine</th><th>Component</th><th>Action</th><th>Source</th></tr></thead>
            <tbody>{data.recent_maintenance.map((m) => <tr key={m.id}><td className="whitespace-nowrap tabular-nums">{m.date}</td><td>{m.machine_id}</td><td>{m.component}</td><td>{m.action}</td><td><Badge tone={m.source === "feedback" ? "confirmed" : "low"}>{m.source}</Badge></td></tr>)}</tbody>
          </table>
        </Card>
        <Card title="Incidents by severity">
          <div className="space-y-2">
            {(["high", "medium", "low"] as const).map((s) => (
              <div key={s} className="flex items-center justify-between text-sm"><Badge>{s}</Badge><span className="tabular-nums font-medium">{data.incident_severity[s] ?? 0}</span></div>
            ))}
          </div>
          <div className="mt-4"><Notice>Severity is a documented rule on episode duration and peak deviation, not a safety rating.</Notice></div>
        </Card>
      </div>
    </>
  );
}
