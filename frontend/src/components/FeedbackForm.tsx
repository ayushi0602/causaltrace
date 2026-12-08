import { CheckCircle2, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Meta } from "../api";
import { Button, ErrorBox, Input, Notice, Select, pct } from "./ui";

export default function FeedbackForm({ investigationId, suggestedCause, suggestedLabel, onDone }: {
  investigationId: number; suggestedCause: string; suggestedLabel: string; onDone?: () => void;
}) {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [verdict, setVerdict] = useState<"confirmed" | "rejected">("confirmed");
  const [actual, setActual] = useState<string>("");
  const [notes, setNotes] = useState("");
  const [action, setAction] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [updatePriors, setUpdatePriors] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Awaited<ReturnType<typeof api.feedback>> | null>(null);

  useEffect(() => { api.meta().then(setMeta).catch(() => undefined); }, []);

  const submit = async () => {
    setBusy(true); setError(null);
    try {
      const r = await api.feedback({ investigation_id: investigationId, verdict, actual_cause: verdict === "rejected" ? actual || null : null,
        notes, action_taken: action, reviewer, update_priors: updatePriors });
      setResult(r);
      onDone?.();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };

  if (result) {
    return (
      <div className="space-y-3 text-sm">
        <div className="flex items-center gap-2 font-medium text-emerald-700"><CheckCircle2 className="h-4 w-4" />Feedback #{result.feedback.id} stored. Incident status: {result.incident_status}.</div>
        {result.prior_changes.length > 0 ? (
          <div>
            <div className="mb-1 text-xs font-medium text-slate-600">Prior changes (recorded in prior history with reason)</div>
            <table className="tbl w-full"><thead><tr><th>Cause</th><th>Old prior</th><th>New prior</th></tr></thead>
              <tbody>{result.prior_changes.map((c) => <tr key={c.cause}><td>{meta?.causes.find((x) => x.key === c.cause)?.label ?? c.cause}</td><td className="tabular-nums">{pct(c.old_prior, 2)}</td><td className="tabular-nums">{pct(c.new_prior, 2)}</td></tr>)}</tbody></table>
          </div>
        ) : <Notice>{result.note}</Notice>}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="text-sm">Suggested top cause: <b>{suggestedLabel}</b></div>
      <div className="flex flex-wrap gap-2">
        <Button variant={verdict === "confirmed" ? "primary" : "secondary"} onClick={() => setVerdict("confirmed")}><CheckCircle2 className="h-4 w-4" />Confirm suggestion</Button>
        <Button variant={verdict === "rejected" ? "primary" : "secondary"} onClick={() => setVerdict("rejected")}><XCircle className="h-4 w-4" />Reject suggestion</Button>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {verdict === "rejected" && (
          <Select label="Actual cause (if known)" value={actual} onChange={(e) => setActual(e.target.value)}>
            <option value="">Unknown / not determined</option>
            {meta?.causes.filter((c) => c.key !== suggestedCause).map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
          </Select>
        )}
        <Input label="Maintenance action taken" placeholder="e.g. Cleaned coolant strainer" value={action} onChange={(e) => setAction(e.target.value)} maxLength={500} />
        <Input label="Reviewer" placeholder="Name or ID" value={reviewer} onChange={(e) => setReviewer(e.target.value)} maxLength={100} />
      </div>
      <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">Notes
        <textarea className="min-h-[70px] rounded-lg border border-slate-300 px-2.5 py-2 text-sm text-slate-800 focus:border-navy-400 focus:outline-none focus:ring-2 focus:ring-navy-100" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} placeholder="Inspection findings, context…" />
      </label>
      <label className="flex items-center gap-2 text-xs text-slate-600">
        <input type="checkbox" checked={updatePriors} onChange={(e) => setUpdatePriors(e.target.checked)} />
        Use this review to update Bayesian priors (only when an actual cause is known; every change is logged with its reason)
      </label>
      {error && <ErrorBox message={error} />}
      <Button onClick={submit} disabled={busy}>{busy ? "Saving…" : "Submit review"}</Button>
    </div>
  );
}
