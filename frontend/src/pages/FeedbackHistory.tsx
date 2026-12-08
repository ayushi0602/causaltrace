import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import FeedbackForm from "../components/FeedbackForm";
import { Badge, Button, Card, Empty, ErrorBox, Input, Notice, PageHeader, Select, Spinner, fmtTs, pct, useAsync } from "../components/ui";

export default function FeedbackHistory() {
  const machines = useAsync(() => api.machines(), []);
  const [f, setF] = useState({ machine_id: "", date_from: "", date_to: "", severity: "", status: "" });
  const history = useAsync(() => api.history(f), [f]);
  const queue = useAsync(() => api.investigations("awaiting_review"), []);
  const feedback = useAsync(() => api.feedbackList(), []);
  const priors = useAsync(() => api.priors(), []);
  const priorHist = useAsync(() => api.priorHistory(), []);
  const [reviewing, setReviewing] = useState<number | null>(null);
  const refresh = () => { history.reload(); queue.reload(); feedback.reload(); priors.reload(); priorHist.reload(); };

  const updates = (priorHist.data ?? []).filter((h) => h.feedback_id !== null);
  const rows = history.data ?? [];
  const diag = rows.reduce<Record<string, number>>((a, r) => { a[r.diagnosis ?? "?"] = (a[r.diagnosis ?? "?"] ?? 0) + 1; return a; }, {});

  return (
    <>
      <PageHeader title="Feedback & History" description="Review queue, stored engineer feedback, prior updates (with reasons) and the filterable incident history." />
      <div className="grid gap-5 xl:grid-cols-2">
        <Card title="Review queue" subtitle="Investigations awaiting an engineer's verdict">
          {queue.loading ? <Spinner /> : queue.data?.length ? (
            <ul className="space-y-2">
              {queue.data.map((q) => (
                <li key={q.id} className="rounded-lg border border-slate-200 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                    <div><b>#{q.id}</b> · {q.machine_id} · {q.title}<div className="text-xs text-slate-500">Suggested: {q.top_cause_label} ({pct(q.top_posterior)}) · <Link className="text-navy-600 underline" to={`/reports/${q.id}`}>report</Link></div></div>
                    <Button variant={reviewing === q.id ? "primary" : "secondary"} onClick={() => setReviewing(reviewing === q.id ? null : q.id)}>{reviewing === q.id ? "Close" : "Review"}</Button>
                  </div>
                  {reviewing === q.id && <div className="mt-3 border-t border-slate-100 pt-3"><FeedbackForm investigationId={q.id} suggestedCause={q.top_cause} suggestedLabel={q.top_cause_label} onDone={refresh} /></div>}
                </li>
              ))}
            </ul>
          ) : <Empty>Nothing awaiting review.</Empty>}
        </Card>
        <Card title="Bayesian priors" subtitle="Documented prior vs current prior (after recorded feedback)">
          {priors.data && (
            <ResponsiveContainer width="100%" height={250}>
              <BarChart data={priors.data.map((p) => ({ name: p.label, Documented: +(p.documented_prior * 100).toFixed(2), Current: +(p.current_prior * 100).toFixed(2) }))} layout="vertical" margin={{ left: 10 }}>
                <CartesianGrid stroke="#eef1f5" horizontal={false} />
                <XAxis type="number" unit="%" tick={{ fontSize: 10 }} />
                <YAxis type="category" dataKey="name" width={160} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v: number) => `${v}%`} contentStyle={{ fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Documented" fill="#c5d0e6" barSize={6} />
                <Bar dataKey="Current" fill="#26396a" barSize={6} />
              </BarChart>
            </ResponsiveContainer>
          )}
          <Notice>Priors are pseudo-counts: the documented priors count as 20 past incidents, and each reviewed incident with a known cause adds 1. Illustrative, not validated.</Notice>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <Card title="Stored feedback" subtitle="SQLite table: feedback">
          {feedback.data?.length ? (
            <div className="max-h-80 overflow-auto"><table className="tbl w-full"><thead><tr><th>#</th><th>Incident</th><th>Suggested</th><th>Verdict</th><th>Actual</th><th>Action taken</th></tr></thead>
              <tbody>{feedback.data.map((x) => <tr key={x.id}><td>{x.id}</td><td className="text-xs">#{x.incident_id} {x.machine_id}</td><td className="text-xs">{x.suggested_label}</td><td><Badge>{x.verdict}</Badge></td><td className="text-xs">{x.actual_label ?? "–"}</td><td className="text-xs">{x.action_taken || "–"}{x.notes ? <div className="text-slate-400">{x.notes}</div> : null}</td></tr>)}</tbody></table></div>
          ) : <Empty>No feedback recorded yet.</Empty>}
        </Card>
        <Card title="Prior change history" subtitle="Old → new estimate with the recorded reason (never changed silently)">
          {updates.length ? (
            <div className="max-h-80 overflow-auto"><table className="tbl w-full"><thead><tr><th>Cause</th><th>Old</th><th>New</th><th>Reason</th></tr></thead>
              <tbody>{updates.map((h) => <tr key={h.id}><td className="text-xs">{h.label}</td><td className="tabular-nums text-xs">{pct(h.old_prior, 2)}</td><td className={`tabular-nums text-xs ${h.new_prior > h.old_prior ? "text-emerald-700" : "text-rose-700"}`}>{pct(h.new_prior, 2)}</td><td className="text-xs text-slate-600">{h.reason}<div className="text-slate-400">{fmtTs(h.created_at)}</div></td></tr>)}</tbody></table></div>
          ) : <Empty>Priors are still the documented initial values ({priorHist.data?.length ?? 0} initialisation records).</Empty>}
        </Card>
      </div>

      <Card className="mt-5" title="Incident history" subtitle={Object.entries(diag).map(([k, v]) => `${v} ${k}`).join(" · ") || "Filter by machine, date, severity and status"}>
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <Select label="Machine" value={f.machine_id} onChange={(e) => setF({ ...f, machine_id: e.target.value })}><option value="">All</option>{machines.data?.map((m) => <option key={m.machine_id} value={m.machine_id}>{m.machine_id}</option>)}</Select>
          <Input label="From" type="date" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} />
          <Input label="To" type="date" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} />
          <Select label="Severity" value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}><option value="">All</option><option>high</option><option>medium</option><option>low</option></Select>
          <Select label="Status" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}><option value="">All</option><option>open</option><option>investigated</option><option>confirmed</option><option>rejected</option></Select>
          <Button variant="ghost" onClick={() => setF({ machine_id: "", date_from: "", date_to: "", severity: "", status: "" })}>Clear</Button>
        </div>
        {history.loading ? <Spinner /> : history.error ? <ErrorBox message={history.error} /> : rows.length ? (
          <div className="overflow-auto"><table className="tbl w-full"><thead><tr><th>#</th><th>Machine</th><th>Window</th><th>Severity</th><th>Status</th><th>Suggested cause</th><th>Diagnosis</th><th>Outcome / action</th></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.id}><td>{r.id}</td><td>{r.machine_id}</td><td className="whitespace-nowrap text-xs">{fmtTs(r.start_ts)}<div className="text-slate-400">→ {fmtTs(r.end_ts)}</div></td>
                <td><Badge>{r.severity}</Badge></td><td><Badge>{r.status}</Badge></td>
                <td className="text-xs">{r.top_cause_label ? <>{r.top_cause_label} <span className="text-slate-400">{pct(r.top_posterior)}</span></> : <Link className="text-navy-600 underline" to={`/investigate?incident=${r.id}`}>investigate</Link>}</td>
                <td><Badge>{r.diagnosis ?? "–"}</Badge></td>
                <td className="text-xs">{r.actual_cause_label ? <b>{r.actual_cause_label}</b> : null}{r.action_taken ? <div>{r.action_taken}</div> : null}{!r.actual_cause_label && !r.action_taken && "–"}</td></tr>))}</tbody></table></div>
        ) : <Empty>No incidents match the filters.</Empty>}
      </Card>
    </>
  );
}
