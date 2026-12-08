import { FileUp, RotateCcw, Search } from "lucide-react";
import { useRef, useState } from "react";
import { api } from "../api";
import { Badge, Button, Card, ErrorBox, Input, Notice, PageHeader, Select, Spinner, fmtTs, useAsync } from "../components/ui";

const KINDS = {
  sensor: { label: "Sensor dataset (CSV)", accept: ".csv", help: "Columns: machine_id, timestamp and at least one of temperature, pressure, vibration, speed. Optional error_code and maintenance_event columns. Aliases like temp, rpm, vib are accepted. Missing sensor columns are stored as missing, never imputed." },
  log: { label: "Operational log (TXT / CSV)", accept: ".txt,.log,.csv", help: "TXT: `timestamp | machine_id | level | error_code | message`, or free text containing a timestamp and a machine ID (e.g. P-101); error codes like E520 are extracted. CSV: timestamp, machine_id, message and/or error_code." },
  maintenance: { label: "Maintenance log (CSV)", accept: ".csv", help: "Columns: date, machine_id, action; optional component, notes/technician. Actions are categorised (lubrication, cooling service, valve work…)." },
} as const;

export default function DataUpload() {
  const datasets = useAsync(() => api.datasets(), []);
  const documents = useAsync(() => api.documents(), []);
  const [kind, setKind] = useState<keyof typeof KINDS>("sensor");
  const [docType, setDocType] = useState("manual");
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Awaited<ReturnType<typeof api.ragSearch>>["passages"] | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const docRef = useRef<HTMLInputElement>(null);

  const uploadData = async () => {
    const f = fileRef.current?.files?.[0];
    if (!f) return setMsg({ ok: false, text: "Choose a file first." });
    setBusy("data"); setMsg(null);
    try {
      const r = await api.upload(kind, f);
      const det = r.anomaly_detection.map((d) => `${d.machine_id}: ${d.anomalies} anomalies, ${d.incidents_created ?? 0} new incidents`).join("; ");
      setMsg({ ok: true, text: `${r.dataset.filename}: ${r.dataset.rows_accepted} rows accepted, ${r.dataset.rows_rejected} rejected. ${r.dataset.message ?? ""} ${det ? "Anomaly detection re-run: " + det : ""}` });
      if (fileRef.current) fileRef.current.value = "";
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); } finally { setBusy(null); datasets.reload(); }
  };
  const uploadDoc = async () => {
    const f = docRef.current?.files?.[0];
    if (!f) return setMsg({ ok: false, text: "Choose a document first." });
    setBusy("doc"); setMsg(null);
    try {
      const d = await api.uploadDocument(f, docType);
      setMsg({ ok: true, text: `${d.name}: ${d.pages} page(s), ${d.chunks} chunk(s) embedded and indexed in FAISS. Mentions: ${d.mentioned_causes.join(", ") || "no modelled cause"}.` });
      if (docRef.current) docRef.current.value = "";
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); } finally { setBusy(null); documents.reload(); datasets.reload(); }
  };
  const reset = async () => {
    if (!window.confirm("Reload the synthetic sample data? This deletes all uploads, investigations and feedback.")) return;
    setBusy("reset"); setMsg(null);
    try {
      const r = await api.resetSample();
      setMsg({ ok: true, text: `Sample data reloaded: ${Object.entries(r.summary).map(([k, v]) => `${v} ${k}`).join(", ")}.` });
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); } finally { setBusy(null); datasets.reload(); documents.reload(); }
  };
  const search = async () => { if (q.trim().length < 2) return; setHits((await api.ragSearch(q, 5)).passages); };

  return (
    <>
      <PageHeader title="Data Upload" description="Upload sensor datasets, operational logs, maintenance logs and technical documents. Files are validated before anything is stored."
        actions={<Button variant="secondary" onClick={reset} disabled={busy !== null}><RotateCcw className="h-4 w-4" />{busy === "reset" ? "Reloading…" : "Reload sample data"}</Button>} />
      {msg && <div className="mb-4">{msg.ok ? <Notice>{msg.text}</Notice> : <ErrorBox message={msg.text} />}</div>}
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Sensor data, logs, maintenance" subtitle="Validated, then stored in SQLite; sensor uploads re-run Isolation Forest for the affected machines">
          <div className="space-y-3">
            <Select label="Dataset type" value={kind} onChange={(e) => setKind(e.target.value as keyof typeof KINDS)}>
              {Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </Select>
            <p className="text-xs leading-relaxed text-slate-500">{KINDS[kind].help}</p>
            <input ref={fileRef} type="file" accept={KINDS[kind].accept} className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-navy-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-navy-700" />
            <Button onClick={uploadData} disabled={busy !== null}><FileUp className="h-4 w-4" />{busy === "data" ? "Validating…" : "Upload & validate"}</Button>
          </div>
        </Card>
        <Card title="Technical documents" subtitle="PDF / TXT / MD → text extraction → chunking (LangChain) → Sentence-Transformers embeddings → FAISS">
          <div className="space-y-3">
            <Select label="Document type" value={docType} onChange={(e) => setDocType(e.target.value)}>
              <option value="manual">Manual</option><option value="maintenance_report">Maintenance report</option><option value="procedure">Procedure</option><option value="reference">Reference</option>
            </Select>
            <input ref={docRef} type="file" accept=".pdf,.txt,.md" className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-navy-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-navy-700" />
            <Button onClick={uploadDoc} disabled={busy !== null}><FileUp className="h-4 w-4" />{busy === "doc" ? "Embedding…" : "Upload & index"}</Button>
            <p className="text-xs text-slate-500">Scanned PDFs without a text layer are rejected (no OCR).</p>
          </div>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-5">
        <Card className="xl:col-span-3" title="Ingestion status" subtitle="Every upload attempt, including rejected files">
          {datasets.loading ? <Spinner /> : (
            <div className="max-h-[420px] overflow-auto">
              <table className="tbl w-full"><thead><tr><th>File</th><th>Type</th><th>Accepted</th><th>Rejected</th><th>Status</th><th>Uploaded</th></tr></thead>
                <tbody>{datasets.data?.map((d) => (
                  <tr key={d.id}><td><div className="font-medium">{d.filename}</div>{d.message && d.message !== "OK" && <div className="max-w-md text-xs text-slate-500">{d.message}</div>}</td>
                    <td>{d.kind}</td><td className="tabular-nums">{d.rows_accepted}</td><td className="tabular-nums">{d.rows_rejected}</td>
                    <td className="space-x-1"><Badge>{d.status}</Badge>{d.is_sample ? <Badge tone="synthetic">synthetic sample</Badge> : null}</td><td className="whitespace-nowrap text-xs">{fmtTs(d.uploaded_at)}</td></tr>))}</tbody></table>
            </div>
          )}
        </Card>
        <Card className="xl:col-span-2" title="Indexed documents">
          <ul className="space-y-2 text-sm">
            {documents.data?.map((d) => (
              <li key={d.id} className="flex items-start justify-between gap-2">
                <div><div className="font-medium text-slate-800">{d.name}</div><div className="text-xs text-slate-500">{d.doc_type} · {d.pages} page(s) · {d.chunks} chunks</div></div>
                {d.is_sample ? <Badge tone="synthetic">synthetic</Badge> : <Badge tone="sample">uploaded</Badge>}
              </li>
            ))}
          </ul>
          <div className="mt-4 border-t border-slate-100 pt-4">
            <div className="flex items-end gap-2"><Input className="flex-1" label="Test retrieval" placeholder="e.g. pressure hunting after valve work" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} />
              <Button variant="secondary" onClick={search}><Search className="h-4 w-4" /></Button></div>
            {hits && <ul className="mt-3 space-y-2 text-xs">{hits.map((h, i) => <li key={i}><span className="tabular-nums text-slate-400">{h.score.toFixed(3)}</span> <b>{h.document}</b>: {h.text.slice(0, 140)}…</li>)}</ul>}
          </div>
        </Card>
      </div>
    </>
  );
}
