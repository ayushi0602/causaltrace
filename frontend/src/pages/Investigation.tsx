import { CheckCircle2, ChevronDown, ChevronRight, Circle, Clock, Loader2, Play, XCircle } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError, api, type EvidenceItem, type Incident, type InvestigationRun, type SensorPoint, type Step } from "../api";
import FeedbackForm from "../components/FeedbackForm";
import ReportView from "../components/ReportView";
import SensorCharts, { ContributionBars } from "../components/SensorCharts";
import { Badge, Button, Card, Empty, ErrorBox, Input, Notice, PageHeader, ProbBar, Select, Spinner, fmtTs, pct, useAsync } from "../components/ui";

const STEP_LABELS = ["1. Incident / machine selection", "2. Sensor readings", "3. Anomaly detection", "4. Error codes & events",
  "5. Document retrieval (RAG)", "6. Knowledge graph query", "7. Bayesian root cause ranking", "8. Diagnostic report", "9. Human review"];

function EvidenceBadge({ item }: { item: EvidenceItem }) {
  if (item.value === null) return <Badge tone="low">missing</Badge>;
  return item.value ? <Badge tone="high">observed</Badge> : <Badge tone="confirmed">not observed</Badge>;
}

function EvidenceTable({ items }: { items: Record<string, EvidenceItem> }) {
  return (
    <table className="tbl w-full"><tbody>
      {Object.entries(items).map(([k, v]) => <tr key={k}><td className="whitespace-nowrap font-mono text-xs">{k}</td><td><EvidenceBadge item={v} /></td><td className="text-xs text-slate-600">{v.detail}</td></tr>)}
    </tbody></table>
  );
}

function StepOutput({ step }: { step: Step }) {
  const o = step.output;
  if (!o) return null;
  switch (step.key) {
    case "select_incident":
      return <div className="text-xs text-slate-600">Components: {o.components.map((c: { component: string; sensors: string[] }) => `${c.component}${c.sensors.length ? ` (${c.sensors.join(", ")})` : ""}`).join(" · ")}</div>;
    case "sensor_readings":
      return (
        <table className="tbl w-full"><thead><tr><th>Sensor</th><th>Baseline median</th><th>Window mean</th><th>Min</th><th>Max</th><th>Missing</th></tr></thead>
          <tbody>{Object.entries(o.per_sensor as Record<string, Record<string, number | null>>).map(([s, v]) => (
            <tr key={s}><td>{s}</td>{["baseline_median", "window_mean", "window_min", "window_max", "missing_readings"].map((k) => <td key={k} className="tabular-nums">{v[k] ?? "–"}</td>)}</tr>))}</tbody></table>
      );
    case "anomaly_detection":
      return (
        <div className="grid gap-4 2xl:grid-cols-2">
          <div><div className="mb-1 text-xs text-slate-500">{o.anomaly_count} of {o.readings} readings flagged · peak score {o.peak_score} · {o.method}</div>
            {Object.keys(o.mean_contributions).length ? <ContributionBars contributions={o.mean_contributions} /> : <p className="text-xs text-slate-500">No flagged readings in window.</p>}</div>
          <div><div className="mb-1 text-xs font-medium text-slate-600">Symptom evidence (robust z-score rules)</div><EvidenceTable items={o.symptoms} /></div>
        </div>
      );
    case "error_codes_events": {
      const present = Object.fromEntries(Object.entries(o.error_codes as Record<string, EvidenceItem>).filter(([, v]) => v.value !== false));
      return (
        <div className="grid gap-4 2xl:grid-cols-2">
          <div><div className="mb-1 text-xs font-medium text-slate-600">Error codes (present or missing; absent codes hidden)</div>
            {Object.keys(present).length ? <EvidenceTable items={present} /> : <p className="text-xs text-slate-500">No error codes logged in the window.</p>}
            <div className="mt-2 text-xs text-slate-500">{o.log_events.length} log events in window</div></div>
          <div><div className="mb-1 text-xs font-medium text-slate-600">Maintenance-history evidence</div><EvidenceTable items={o.maintenance_evidence} /></div>
        </div>
      );
    }
    case "rag_documents":
      return (
        <div className="space-y-1.5 text-xs">
          <div className="text-slate-500">Query: <span className="italic">{o.query}</span></div>
          {o.passages.map((p: { document: string; score: number; text: string }, i: number) => (
            <div key={i} className="flex gap-2"><span className="w-12 shrink-0 tabular-nums text-slate-500">{p.score.toFixed(3)}</span><span><b>{p.document}</b>: {p.text.slice(0, 160)}…</span></div>
          ))}
        </div>
      );
    case "graph_query":
      return (
        <div className="space-y-2 text-xs">
          <div className="text-slate-500">Backend: {o.backend} · symptoms: {o.symptoms.join(", ") || "none"} · codes: {o.error_codes.join(", ") || "none"}</div>
          {o.candidates.map((c: { cause: string; name: string; paths: string[]; components: string[] }) => (
            <div key={c.cause}><b>{c.name}</b>{c.components.length ? <span className="text-slate-500"> · {c.components.join(", ")}</span> : null}
              <ul className="ml-3 font-mono text-[11px] text-slate-600">{c.paths.slice(0, 3).map((p) => <li key={p}>{p}</li>)}</ul></div>
          ))}
          {!o.candidates.length && <p className="text-slate-500">No candidate reachable: no symptom or code observed.</p>}
        </div>
      );
    case "bayesian_ranking":
      return (
        <div className="grid gap-4 2xl:grid-cols-2">
          <div className="space-y-1.5">
            {o.ranking.map((r: { cause: string; label: string; prior: number; posterior: number }) => (
              <div key={r.cause} className="grid grid-cols-[150px_1fr_52px] items-center gap-2 text-xs">
                <span className="truncate text-slate-700">{r.label}</span><ProbBar value={r.posterior} /><span className="text-right tabular-nums">{pct(r.posterior)}</span>
              </div>
            ))}
            <p className="pt-1 text-[11px] text-slate-500">{o.confidence}. Priors: {o.priors_source}.</p>
          </div>
          <div>
            <div className="mb-1 text-xs font-medium text-slate-600">Which observations influenced the ranking (top cause vs. all others)</div>
            <table className="tbl w-full"><thead><tr><th>Observation</th><th>P(e|top)</th><th>P(e|others)</th><th>log₁₀ LR</th></tr></thead>
              <tbody>{o.influences.slice(0, 8).map((f: { variable: string; observed: boolean; description: string; p_given_top: number; p_given_others: number; log10_lr: number; effect: string }) => (
                <tr key={f.variable}><td className="text-xs">{f.observed ? "" : "NOT "}{f.description}</td><td className="tabular-nums text-xs">{f.p_given_top}</td><td className="tabular-nums text-xs">{f.p_given_others}</td>
                  <td className={`tabular-nums text-xs font-medium ${f.log10_lr > 0 ? "text-emerald-700" : "text-rose-700"}`}>{f.log10_lr > 0 ? "+" : ""}{f.log10_lr.toFixed(2)}</td></tr>))}</tbody></table>
            {o.missing.length > 0 && <p className="mt-1 text-[11px] text-slate-500">Missing (excluded, not imputed): {o.missing.join(", ")}</p>}
          </div>
        </div>
      );
    case "diagnostic_report":
      return <div className="text-xs text-slate-500">Report sections: {o.sections.join(", ")}. Full report below.</div>;
    case "human_review":
      return <div className="text-xs text-slate-600">{o.instructions}</div>;
    default:
      return <pre className="overflow-auto text-[11px]">{JSON.stringify(o, null, 2)}</pre>;
  }
}

function StepRow({ step, index, open, toggle }: { step?: Step; index: number; open: boolean; toggle: () => void }) {
  const icon = !step ? <Circle className="h-4 w-4 text-slate-300" />
    : step.status === "completed" ? <CheckCircle2 className="h-4 w-4 text-emerald-600" />
    : step.status === "failed" ? <XCircle className="h-4 w-4 text-rose-600" /> : <Clock className="h-4 w-4 text-amber-600" />;
  return (
    <div className={`rounded-lg border ${step ? "border-slate-200 bg-white" : "border-dashed border-slate-200 bg-slate-50/50"}`}>
      <button className="flex w-full items-center gap-3 px-4 py-2.5 text-left" onClick={toggle} disabled={!step}>
        {icon}
        <span className={`flex-1 text-sm ${step ? "font-medium text-navy-900" : "text-slate-400"}`}>{STEP_LABELS[index]}</span>
        {step && <span className="hidden max-w-[50%] truncate text-xs text-slate-500 md:block">{step.summary}</span>}
        {step && <span className="w-16 text-right text-[11px] tabular-nums text-slate-400">{step.duration_ms.toFixed(0)} ms</span>}
        {step && <Badge>{step.status}</Badge>}
        {step && (open ? <ChevronDown className="h-4 w-4 text-slate-400" /> : <ChevronRight className="h-4 w-4 text-slate-400" />)}
      </button>
      {step && open && <div className="border-t border-slate-100 px-4 py-3"><div className="mb-2 text-xs text-slate-600 md:hidden">{step.summary}</div><StepOutput step={step} /></div>}
    </div>
  );
}

export default function Investigation() {
  const [params] = useSearchParams();
  const incidents = useAsync(() => api.incidents(), []);
  const machines = useAsync(() => api.machines(), []);
  const [mode, setMode] = useState<"incident" | "custom">(params.get("start") ? "custom" : "incident");
  const [incidentId, setIncidentId] = useState<number | null>(params.get("incident") ? Number(params.get("incident")) : null);
  const [machine, setMachine] = useState(params.get("machine") ?? "P-101");
  const [start, setStart] = useState((params.get("start") ?? "2026-11-08 06:00").slice(0, 16).replace(" ", "T"));
  const [end, setEnd] = useState((params.get("end") ?? "2026-11-08 16:00").slice(0, 16).replace(" ", "T"));
  const [filter, setFilter] = useState("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [failedSteps, setFailedSteps] = useState<Step[] | null>(null);
  const [run, setRun] = useState<InvestigationRun | null>(null);
  const [open, setOpen] = useState<Record<string, boolean>>({ anomaly_detection: true, bayesian_ranking: true });
  const [chart, setChart] = useState<SensorPoint[] | null>(null);

  useEffect(() => {
    if (incidentId === null && incidents.data?.length) {
      const firstOpen = incidents.data.find((i) => i.status === "open" && i.severity === "high") ?? incidents.data[0];
      setIncidentId(firstOpen.id);
    }
  }, [incidents.data, incidentId]);

  const list = useMemo(() => (incidents.data ?? []).filter((i) => !filter || i.machine_id === filter), [incidents.data, filter]);
  const selected: Incident | undefined = incidents.data?.find((i) => i.id === incidentId);

  const go = async () => {
    setRunning(true); setError(null); setRun(null); setFailedSteps(null); setChart(null);
    try {
      let id = incidentId;
      if (mode === "custom") {
        const inc = await api.createIncident(machine, start, end);
        id = inc.id;
        setIncidentId(id);
      }
      if (!id) throw new Error("Select an incident first");
      const r = await api.investigate(id);
      setRun(r);
      const s = r.report.incident_summary;
      const pad = (t: string, h: number) => {
        const d = new Date(t.replace(" ", "T")); // parsed and formatted in local time, so no timezone shift
        d.setHours(d.getHours() + h);
        const z = (n: number) => String(n).padStart(2, "0");
        return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())} ${z(d.getHours())}:${z(d.getMinutes())}:00`;
      };
      api.sensors(s.machine_id, pad(s.window_start, -8), pad(s.window_end, 8), 800).then((x) => setChart(x.points)).catch(() => undefined);
      incidents.reload();
    } catch (e) {
      setError((e as Error).message);
      if (e instanceof ApiError && Array.isArray(e.details)) setFailedSteps(e.details as Step[]);
    } finally { setRunning(false); }
  };

  const steps = run?.steps ?? failedSteps ?? [];
  const top = run?.report.top_causes[0];

  return (
    <>
      <PageHeader title="Incident Investigation" description="Runs the LangGraph pipeline: sensor readings → Isolation Forest → error codes & maintenance → RAG documents → knowledge graph → Bayesian ranking → report → human review. Every step's output is shown." />
      <div className="grid gap-5 xl:grid-cols-3">
        <Card title="1 · Select incident or machine window" className="xl:col-span-1">
          <div className="mb-3 flex gap-2">
            <Button variant={mode === "incident" ? "primary" : "secondary"} onClick={() => setMode("incident")}>Detected incident</Button>
            <Button variant={mode === "custom" ? "primary" : "secondary"} onClick={() => setMode("custom")}>Custom window</Button>
          </div>
          {mode === "incident" ? (
            <>
              <Select label="Filter by machine" value={filter} onChange={(e) => setFilter(e.target.value)}>
                <option value="">All machines</option>
                {machines.data?.map((m) => <option key={m.machine_id} value={m.machine_id}>{m.machine_id} · {m.name}</option>)}
              </Select>
              <div className="mt-3 max-h-80 space-y-1.5 overflow-auto pr-1">
                {incidents.loading && <Spinner />}
                {list.map((i) => (
                  <button key={i.id} onClick={() => setIncidentId(i.id)}
                    className={`w-full rounded-lg border px-3 py-2 text-left text-xs transition ${incidentId === i.id ? "border-navy-400 bg-navy-50" : "border-slate-200 hover:bg-slate-50"}`}>
                    <div className="flex items-center justify-between gap-2"><span className="font-medium text-slate-800">#{i.id} · {i.machine_id}</span><span className="flex gap-1"><Badge>{i.severity}</Badge><Badge>{i.status}</Badge></span></div>
                    <div className="mt-0.5 text-slate-600">{i.title}</div>
                    <div className="text-slate-400">{fmtTs(i.start_ts)} → {fmtTs(i.end_ts).slice(11)} · {i.anomaly_count} anomalous</div>
                  </button>
                ))}
                {!incidents.loading && !list.length && <Empty>No incidents. Run anomaly detection on the Sensor Monitoring page.</Empty>}
              </div>
            </>
          ) : (
            <div className="space-y-3">
              <Select label="Machine" value={machine} onChange={(e) => setMachine(e.target.value)}>
                {machines.data?.map((m) => <option key={m.machine_id} value={m.machine_id}>{m.machine_id} · {m.name}</option>)}
              </Select>
              <Input label="Start" type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} />
              <Input label="End" type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} />
              <Notice>A manual incident is created for this window (max 3 days) and investigated like a detected one.</Notice>
            </div>
          )}
          <Button className="mt-4 w-full" onClick={go} disabled={running || (mode === "incident" && !incidentId)}>
            {running ? <><Loader2 className="h-4 w-4 animate-spin" />Running workflow…</> : <><Play className="h-4 w-4" />Run investigation</>}
          </Button>
          {mode === "incident" && selected && <p className="mt-2 text-xs text-slate-500">Selected: #{selected.id} {selected.title}</p>}
        </Card>

        <Card className="xl:col-span-2" title="2 · LangGraph workflow" subtitle={run ? `Investigation #${run.investigation_id} · ${steps.reduce((a, s) => a + s.duration_ms, 0).toFixed(0)} ms total` : "Steps appear with their status and outputs after the run"}>
          {error && <div className="mb-3"><ErrorBox message={error} /></div>}
          <div className="space-y-2">
            {STEP_LABELS.map((_, i) => {
              const st = steps[i];
              return <StepRow key={i} step={st} index={i} open={!!(st && open[st.key])} toggle={() => st && setOpen({ ...open, [st.key]: !open[st.key] })} />;
            })}
          </div>
          {running && <p className="mt-3 flex items-center gap-2 text-xs text-slate-500"><Loader2 className="h-3.5 w-3.5 animate-spin" />Executing all nine nodes on the server…</p>}
        </Card>
      </div>

      {run && (
        <div className="mt-6 space-y-5">
          <Card title="Sensor readings around the incident" subtitle="Shaded band = investigated window; red dots = Isolation Forest flags">
            {chart ? <SensorCharts points={chart} highlight={{ start: run.report.incident_summary.window_start, end: run.report.incident_summary.window_end }} height={100} /> : <Spinner />}
          </Card>
          <ReportView report={run.report} />
          <Card title="9 · Human review" subtitle="Confirm or reject the suggestion. Stored in SQLite; can update priors with a logged reason.">
            {top && <FeedbackForm investigationId={run.investigation_id} suggestedCause={top.cause} suggestedLabel={top.label} onDone={() => incidents.reload()} />}
            <p className="mt-3 text-xs text-slate-500">Report saved: <Link className="text-navy-600 underline" to={`/reports/${run.investigation_id}`}>open in Diagnosis Reports</Link></p>
          </Card>
        </div>
      )}
    </>
  );
}
