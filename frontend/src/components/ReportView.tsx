import { AlertCircle, BookOpen, FileSearch, ListChecks, ScrollText, Wrench } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Report } from "../api";
import { Badge, Card, Notice, ProbBar, fmtTs, pct } from "./ui";

export function PosteriorChart({ report }: { report: Report }) {
  const data = report.posteriors.map((p) => ({ name: p.label, Prior: +(p.prior * 100).toFixed(1), Posterior: +(p.posterior * 100).toFixed(1) }));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data} layout="vertical" margin={{ left: 10, right: 20 }}>
        <CartesianGrid stroke="#eef1f5" horizontal={false} />
        <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 10 }} />
        <YAxis type="category" dataKey="name" width={170} tick={{ fontSize: 11 }} />
        <Tooltip formatter={(v: number) => `${v}%`} contentStyle={{ fontSize: 12 }} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        <Bar dataKey="Prior" fill="#c5d0e6" barSize={7} />
        <Bar dataKey="Posterior" fill="#26396a" barSize={7} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export default function ReportView({ report, compact = false }: { report: Report; compact?: boolean }) {
  const s = report.incident_summary;
  return (
    <div className="space-y-5">
      <Notice tone="warn"><b>Illustrative probabilities.</b> {report.disclaimer} <span className="ml-1 text-amber-700">Mode: {report.mode}.</span></Notice>

      <Card title="Incident summary" subtitle={`Incident #${s.incident_id} · ${s.title}`}>
        <div className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div><div className="text-xs text-slate-500">Machine</div><div className="font-medium">{s.machine_id} · {s.machine_name}</div><div className="text-xs text-slate-500">{s.location}</div></div>
          <div><div className="text-xs text-slate-500">Window</div><div className="font-medium">{fmtTs(s.window_start)}</div><div className="text-xs text-slate-500">→ {fmtTs(s.window_end)}</div></div>
          <div><div className="text-xs text-slate-500">Anomalies</div><div className="font-medium">{report.anomalies.count} / {report.anomalies.readings} readings</div><div className="text-xs text-slate-500">top: {report.anomalies.top_parameters.join(", ") || "–"}</div></div>
          <div><div className="text-xs text-slate-500">Severity · affected components</div><div className="flex items-center gap-2"><Badge>{s.severity}</Badge><span className="font-medium">{report.affected_components.join(", ") || "–"}</span></div></div>
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {report.anomalies.symptoms_observed.length ? report.anomalies.symptoms_observed.map((x) => <Badge key={x} tone="high">{x}</Badge>) : <span className="text-xs text-slate-500">No abnormal sensor symptom in this window.</span>}
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="lg:col-span-3" title="Ranked root causes (model output)" subtitle={`Confidence: ${report.uncertainty.confidence}`}>
          <div className="space-y-4">
            {report.top_causes.map((c, i) => (
              <div key={c.cause} className={`rounded-lg border p-3.5 ${i === 0 ? "border-navy-200 bg-navy-50/40" : "border-slate-200"}`}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="flex h-6 w-6 items-center justify-center rounded-full bg-navy-700 text-xs font-semibold text-white">{i + 1}</span>
                    <span className="font-semibold text-navy-900">{c.label}</span>
                    {c.component && <span className="text-xs text-slate-500">· {c.component}</span>}
                  </div>
                  <div className="text-right">
                    <div className="text-lg font-semibold text-navy-800">{pct(c.posterior)}</div>
                    <div className="text-[11px] text-slate-500">prior {pct(c.prior)}</div>
                  </div>
                </div>
                <div className="mt-2"><ProbBar value={c.posterior} /></div>
                <div className="mt-2 text-[11px] font-medium text-amber-700">{c.status}</div>
                {!compact && (
                  <div className="mt-2 grid gap-2 text-xs md:grid-cols-2">
                    <div>
                      <div className="font-medium text-emerald-700">Supporting observations</div>
                      <ul className="mt-1 space-y-0.5 text-slate-600">{c.supporting_observations.length ? c.supporting_observations.map((o) => <li key={o.variable}>✓ {o.description}{o.detail ? <span className="text-slate-400">: {o.detail}</span> : null}</li>) : <li className="text-slate-400">none</li>}</ul>
                    </div>
                    <div>
                      <div className="font-medium text-rose-700">Observations against</div>
                      <ul className="mt-1 space-y-0.5 text-slate-600">{c.observations_against.length ? c.observations_against.slice(0, 5).map((o) => <li key={o.variable}>✗ {o.description}</li>) : <li className="text-slate-400">none</li>}</ul>
                    </div>
                    {c.graph_paths.length > 0 && (
                      <div className="md:col-span-2">
                        <div className="font-medium text-navy-700">Knowledge-graph paths</div>
                        <ul className="mt-1 space-y-0.5 font-mono text-[11px] text-slate-600">{c.graph_paths.slice(0, 3).map((p) => <li key={p}>{p}</li>)}</ul>
                      </div>
                    )}
                    {c.supporting_documents.length > 0 && <div className="md:col-span-2 text-slate-500">Documents mentioning this cause: {c.supporting_documents.join(", ")}</div>}
                  </div>
                )}
              </div>
            ))}
          </div>
        </Card>
        <Card className="lg:col-span-2" title="Prior vs posterior" subtitle="All modelled causes, including 'Other'">
          <PosteriorChart report={report} />
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title={<span className="flex items-center gap-1.5"><ScrollText className="h-4 w-4" />Supporting sensor observations &amp; logs</span>} subtitle="Measured data (verbatim)">
          <ul className="space-y-1 text-sm">
            {report.supporting_sensor_observations.map((o) => <li key={o.symptom}><b>{o.symptom}</b>: <span className="text-slate-600">{o.detail}</span></li>)}
            {!report.supporting_sensor_observations.length && <li className="text-slate-500">No sensor symptom crossed its threshold.</li>}
          </ul>
          <div className="mt-3 max-h-56 overflow-auto rounded-lg border border-slate-100">
            <table className="tbl w-full"><thead><tr><th>Time</th><th>Code</th><th>Message</th></tr></thead>
              <tbody>{report.relevant_logs.map((e, i) => <tr key={i}><td className="whitespace-nowrap text-xs">{fmtTs(e.timestamp)}</td><td><Badge tone={e.level === "ERROR" ? "high" : "medium"}>{e.error_code}</Badge></td><td className="text-xs">{e.message}</td></tr>)}
                {!report.relevant_logs.length && <tr><td colSpan={3} className="text-xs text-slate-500">No error codes logged in the window.</td></tr>}</tbody></table>
          </div>
        </Card>
        <Card title={<span className="flex items-center gap-1.5"><BookOpen className="h-4 w-4" />Retrieved document evidence</span>} subtitle="Verbatim passages from FAISS retrieval: evidence, not generated text">
          <div className="max-h-80 space-y-2.5 overflow-auto pr-1">
            {report.document_evidence.map((d, i) => (
              <div key={i} className="rounded-lg border border-slate-200 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-navy-800">{d.document}</span>
                  <span className="tabular-nums text-slate-500">relevance {d.score.toFixed(3)}</span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600">“{d.passage}”</p>
                {d.supports.length > 0 && <div className="mt-1.5 flex flex-wrap gap-1">{d.supports.map((x) => <Badge key={x} tone="sample">{`mentions ${x}`}</Badge>)}</div>}
              </div>
            ))}
            {!report.document_evidence.length && <p className="text-sm text-slate-500">No documents indexed.</p>}
          </div>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title={<span className="flex items-center gap-1.5"><Wrench className="h-4 w-4" />Recommended inspection / maintenance</span>} subtitle="Generated by rules from the knowledge graph (ADDRESSED_BY)">
          <ol className="space-y-2 text-sm">
            {report.recommended_actions.map((a, i) => (
              <li key={i} className="flex gap-2"><ListChecks className="mt-0.5 h-4 w-4 shrink-0 text-navy-500" /><div>{a.action}<div className="text-xs text-slate-500">{a.for_cause} · {a.priority}</div></div></li>
            ))}
          </ol>
          {report.maintenance_history.length > 0 && (
            <div className="mt-4">
              <div className="mb-1 text-xs font-medium text-slate-600">Recent maintenance before the incident</div>
              <ul className="space-y-0.5 text-xs text-slate-600">{report.maintenance_history.slice(0, 5).map((m, i) => <li key={i}><span className="tabular-nums text-slate-400">{m.date}</span> · {m.action}</li>)}</ul>
            </div>
          )}
        </Card>
        <Card title={<span className="flex items-center gap-1.5"><FileSearch className="h-4 w-4" />Explanation</span>} subtitle={report.explanation.generated_by}>
          <p className="text-sm leading-relaxed text-slate-700">{report.explanation.text}</p>
          {report.explanation.quoted_evidence.length > 0 && (
            <div className="mt-3 space-y-1.5">
              {report.explanation.quoted_evidence.map((q, i) => <blockquote key={i} className="border-l-2 border-navy-200 pl-3 text-xs italic text-slate-600">“{q.sentence}” <span className="not-italic text-slate-400">({q.document})</span></blockquote>)}
            </div>
          )}
        </Card>
      </div>

      <Card title={<span className="flex items-center gap-1.5"><AlertCircle className="h-4 w-4" />Missing information &amp; uncertainty</span>}>
        <div className="grid gap-4 text-sm md:grid-cols-2">
          <div>
            <div className="mb-1 text-xs font-medium text-slate-600">Evidence not available (excluded from the model, not imputed)</div>
            <ul className="space-y-0.5 text-xs text-slate-600">
              {report.missing_information.map((m) => <li key={m.variable}>• {m.description}: <span className="text-slate-400">{m.detail}</span></li>)}
              {report.missing_notes.map((n) => <li key={n}>• {n}</li>)}
              {!report.missing_information.length && !report.missing_notes.length && <li>All modelled evidence variables were observed.</li>}
            </ul>
          </div>
          <div>
            <div className="mb-1 text-xs font-medium text-slate-600">Uncertainty</div>
            <div className="text-xs text-slate-600">Top posterior {pct(report.uncertainty.top_posterior)} · margin over runner-up {pct(report.uncertainty.margin)}</div>
            <ul className="mt-1 space-y-0.5 text-xs text-slate-500">{report.uncertainty.assumptions.map((a) => <li key={a}>• {a}</li>)}</ul>
          </div>
        </div>
      </Card>
    </div>
  );
}
