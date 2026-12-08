import { Download } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import FeedbackForm from "../components/FeedbackForm";
import ReportView from "../components/ReportView";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, Spinner, fmtTs, pct, useAsync } from "../components/ui";

export default function Reports() {
  const { id } = useParams();
  const nav = useNavigate();
  const list = useAsync(() => api.investigations(), []);
  const selectedId = id ? Number(id) : list.data?.[0]?.id;
  const inv = useAsync(() => (selectedId ? api.investigation(selectedId) : Promise.resolve(null)), [selectedId]);

  const download = async (kind: "md" | "json") => {
    if (!inv.data) return;
    const content = kind === "md" ? await api.reportMarkdown(inv.data.id) : JSON.stringify({ investigation_id: inv.data.id, ...inv.data.report, feedback: inv.data.feedback }, null, 2);
    const url = URL.createObjectURL(new Blob([content], { type: kind === "md" ? "text/markdown" : "application/json" }));
    const a = document.createElement("a");
    a.href = url; a.download = `causaltrace_report_${inv.data.id}.${kind}`; a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <>
      <PageHeader title="Diagnosis Reports" description="Every investigation produces a structured report. Causes stay unconfirmed until an engineer reviews them." />
      <div className="grid gap-5 xl:grid-cols-4">
        <Card title="Investigations" className="xl:col-span-1">
          {list.loading ? <Spinner /> : list.error ? <ErrorBox message={list.error} /> : list.data?.length ? (
            <ul className="max-h-[70vh] space-y-1.5 overflow-auto pr-1">
              {list.data.map((r) => (
                <li key={r.id}>
                  <button onClick={() => nav(`/reports/${r.id}`)} className={`w-full rounded-lg border px-3 py-2 text-left text-xs ${selectedId === r.id ? "border-navy-400 bg-navy-50" : "border-slate-200 hover:bg-slate-50"}`}>
                    <div className="flex items-center justify-between"><span className="font-medium">#{r.id} · {r.machine_id}</span><Badge>{r.status}</Badge></div>
                    <div className="mt-0.5 text-slate-700">{r.top_cause_label} <span className="text-slate-400">{pct(r.top_posterior)}</span></div>
                    <div className="text-slate-400">{fmtTs(r.start_ts)} · {fmtTs(r.created_at)}</div>
                  </button>
                </li>
              ))}
            </ul>
          ) : <Empty>No reports yet. <Link className="text-navy-600 underline" to="/investigate">Run an investigation</Link>.</Empty>}
        </Card>
        <div className="space-y-5 xl:col-span-3">
          {inv.loading && selectedId ? <Spinner /> : inv.error ? <ErrorBox message={inv.error} /> : inv.data ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-sm text-slate-600">Investigation <b>#{inv.data.id}</b> · created {fmtTs(inv.data.created_at)} · <Badge>{inv.data.status}</Badge></div>
                <div className="flex gap-2"><Button variant="secondary" onClick={() => download("md")}><Download className="h-4 w-4" />Markdown</Button><Button variant="secondary" onClick={() => download("json")}><Download className="h-4 w-4" />JSON</Button></div>
              </div>
              {inv.data.feedback && (
                <Card title="Human review">
                  <div className="grid gap-3 text-sm md:grid-cols-4">
                    <div><div className="text-xs text-slate-500">Verdict</div><Badge>{inv.data.feedback.verdict}</Badge></div>
                    <div><div className="text-xs text-slate-500">Actual cause</div>{inv.data.feedback.actual_cause ? (inv.data.report.posteriors.find((p) => p.cause === inv.data!.feedback!.actual_cause)?.label ?? inv.data.feedback.actual_cause) : "not determined"}</div>
                    <div><div className="text-xs text-slate-500">Action taken</div>{inv.data.feedback.action_taken || "–"}</div>
                    <div><div className="text-xs text-slate-500">Reviewer · notes</div>{inv.data.feedback.reviewer || "–"} · {inv.data.feedback.notes || "–"}</div>
                  </div>
                </Card>
              )}
              <ReportView report={inv.data.report} />
              {inv.data.status === "awaiting_review" && inv.data.report.top_causes[0] && (
                <Card title="Human review" subtitle="This report has not been reviewed yet">
                  <FeedbackForm investigationId={inv.data.id} suggestedCause={inv.data.report.top_causes[0].cause} suggestedLabel={inv.data.report.top_causes[0].label} onDone={() => list.reload()} />
                </Card>
              )}
            </>
          ) : <Empty>Select a report.</Empty>}
        </div>
      </div>
    </>
  );
}
