// Typed API client for the CausalTrace backend (proxied at /api by Vite / nginx).

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init);
  const text = await res.text();
  const body = text ? (() => { try { return JSON.parse(text); } catch { return text; } })() : null;
  if (!res.ok) {
    const err = body?.error;
    throw new ApiError(res.status, err?.code ?? "error", err?.message ?? `Request failed (${res.status})`, err?.details);
  }
  return body as T;
}

const json = (method: string, data: unknown): RequestInit => ({
  method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
});

export const qs = (params: Record<string, string | number | undefined | null>) => {
  const p = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  return p.length ? "?" + new URLSearchParams(p.map(([k, v]) => [k, String(v)])).toString() : "";
};

// ------------------------------------------------------------------ types
export interface Machine { machine_id: string; name: string; machine_type: string; location: string; open_incidents: number; anomalies: number; last_reading: string | null; }
export interface Incident {
  id: number; machine_id: string; title: string; start_ts: string; end_ts: string; severity: "low" | "medium" | "high";
  status: string; anomaly_count: number; peak_score: number; source: string; created_at: string;
  investigation_id?: number | null; top_cause?: string | null; top_cause_label?: string | null; top_posterior?: number | null;
  verdict?: string | null; actual_cause?: string | null; actual_cause_label?: string | null; action_taken?: string | null;
  notes?: string | null; reviewer?: string | null; diagnosis?: string;
}
export interface MaintenanceEvent { id: number; machine_id: string; date: string; component: string; action: string; notes: string; source: string; }
export interface LogEvent { id?: number; timestamp: string; level: string; error_code: string | null; message: string; }
export interface MachineDetail {
  machine_id: string; name: string; machine_type: string; location: string;
  components: { component: string; sensors: string[] }[];
  stats: { readings: number; first: string; last: string }; anomalies: number;
  incidents: Incident[]; maintenance: MaintenanceEvent[]; error_events: LogEvent[];
}
export interface SensorPoint {
  timestamp: string; temperature: number | null; pressure: number | null; vibration: number | null; speed: number | null;
  score: number | null; is_anomaly: number | null; contributions: Record<string, number> | null;
}
export interface SensorSeries { machine_id: string; total_points: number; returned_points: number; downsample_step: number; points: SensorPoint[]; }
export interface Episode { start: string; end: string; points: number; peak_score: number; peak_deviation: number | null; contributions: Record<string, number>; top_parameters: string[]; severity: string; }
export interface Dataset { id: number; name: string; kind: string; filename: string; rows_accepted: number; rows_rejected: number; status: string; message: string | null; is_sample: number; uploaded_at: string; }
export interface DocumentRec { id: number; name: string; doc_type: string; pages: number; chunks: number; mentioned_causes: string[]; is_sample: number; uploaded_at: string; }

export interface EvidenceItem { value: boolean | null; source?: string; detail: string; statistic?: number; }
export interface Step { key: string; name: string; status: "completed" | "awaiting_review" | "failed"; duration_ms: number; summary: string; output: any; }
export interface RankedCause { cause: string; label: string; prior: number; posterior: number; }
export interface TopCause extends RankedCause {
  status: string; supporting_observations: { variable: string; description: string; detail: string | null }[];
  observations_against: { variable: string; description: string; detail: string | null }[];
  graph_paths: string[]; in_graph_candidates: boolean; supporting_documents: string[]; component: string | null;
}
export interface Report {
  mode: string; disclaimer: string;
  incident_summary: { incident_id: number; title: string; machine_id: string; machine_name: string; machine_type: string; location: string; window_start: string; window_end: string; severity: string; };
  anomalies: { count: number; readings: number; peak_score: number; top_parameters: string[]; symptoms_observed: string[] };
  affected_components: string[]; top_causes: TopCause[]; posteriors: RankedCause[];
  supporting_sensor_observations: { symptom: string; detail: string }[];
  relevant_logs: LogEvent[]; maintenance_history: { date: string; component: string; action: string; category: string }[];
  document_evidence: { document: string; doc_type: string; score: number; passage: string; supports: string[] }[];
  recommended_actions: { action: string; for_cause: string; priority: string }[];
  explanation: { text: string; quoted_evidence: { document: string; sentence: string }[]; generated_by: string };
  missing_information: { variable: string; description: string; detail: string }[]; missing_notes: string[];
  uncertainty: { confidence: string; top_posterior: number; margin: number; assumptions: string[] };
  review_status: string;
}
export interface Feedback { id: number; investigation_id: number; incident_id: number; suggested_cause: string; verdict: string; actual_cause: string | null; notes: string; action_taken: string; reviewer: string; update_priors: number; created_at: string; suggested_label?: string; actual_label?: string | null; machine_id?: string; title?: string; }
export interface InvestigationRun { investigation_id: number; incident_id: number; steps: Step[]; report: Report; }
export interface Investigation { id: number; incident_id: number; machine_id: string; created_at: string; status: string; top_cause: string; top_posterior: number; steps: Step[]; report: Report; feedback: Feedback | null; evidence_records: { evidence_key: string; value: string; source: string; detail: string; review_status: string; linked_cause: string | null }[]; }
export interface InvestigationSummary { id: number; incident_id: number; machine_id: string; created_at: string; status: string; top_cause: string; top_cause_label: string; top_posterior: number; title: string; severity: string; start_ts: string; end_ts: string; }
export interface GraphNode { id: string; label: string; name: string; key: string; machine_id?: string; [k: string]: unknown; }
export interface GraphEdge { source: string; target: string; rel: string; }
export interface Meta { causes: { key: string; label: string }[]; symptoms: { key: string; label: string }[]; error_codes: { code: string; description: string }[]; evidence_variables: { key: string; group: string; description: string }[]; }
export interface Prior { cause: string; label: string; documented_prior: number; current_prior: number; }
export interface PriorHistory { id: number; cause: string; label: string; old_prior: number; new_prior: number; reason: string; feedback_id: number | null; created_at: string; }
export interface Dashboard {
  totals: Record<string, number>; incident_status: Record<string, number>; incident_severity: Record<string, number>;
  anomalies_per_day: Record<string, number | string>[]; suggested_causes: { cause: string; label: string; count: number }[];
  confirmed_causes: { cause: string; label: string; count: number }[]; review_outcomes: { confirmed: number; rejected: number; awaiting_review: number };
  machines: Machine[]; recent_incidents: Incident[]; recent_maintenance: MaintenanceEvent[];
}
export interface BayesResult {
  ranking: (RankedCause & { factors: Record<string, number>; supporting: string[]; against: string[] })[];
  top_cause: string; top_posterior: number; margin: number; confidence: string; has_abnormal_evidence: boolean;
  influences: { variable: string; observed: boolean; description: string; group: string; p_given_top: number; p_given_others: number; log10_lr: number; effect: string }[];
  observed: Record<string, boolean>; missing: string[]; assumptions: string[];
}

// ------------------------------------------------------------------ endpoints
export const api = {
  health: () => request<{ status: string; graph_backend: string; indexed_chunks: number; llm: string }>("/health"),
  meta: () => request<Meta>("/meta"),
  dashboard: () => request<Dashboard>("/analytics/dashboard"),
  machines: () => request<Machine[]>("/machines"),
  machine: (id: string) => request<MachineDetail>(`/machines/${encodeURIComponent(id)}`),
  sensors: (id: string, start?: string, end?: string, maxPoints = 1500) =>
    request<SensorSeries>(`/machines/${encodeURIComponent(id)}/sensors${qs({ start, end, max_points: maxPoints })}`),
  runAnomalies: (machine_id?: string) => request<{ results: { machine_id: string; readings: number; anomalies: number; incidents_created?: number }[] }>("/anomalies/run", json("POST", { machine_id })),
  episodes: (machine_id: string) => request<Episode[]>(`/anomalies/episodes${qs({ machine_id })}`),
  datasets: () => request<Dataset[]>("/datasets"),
  documents: () => request<DocumentRec[]>("/documents"),
  upload: (kind: string, file: File) => {
    const f = new FormData(); f.append("kind", kind); f.append("file", file);
    return request<{ dataset: Dataset & { machines: string[] }; anomaly_detection: { machine_id: string; anomalies: number; incidents_created?: number }[] }>("/datasets/upload", { method: "POST", body: f });
  },
  uploadDocument: (file: File, docType: string) => {
    const f = new FormData(); f.append("file", file); f.append("doc_type", docType);
    return request<DocumentRec>("/documents/upload", { method: "POST", body: f });
  },
  resetSample: () => request<{ summary: Record<string, number> }>("/datasets/reset-sample", { method: "POST" }),
  ragSearch: (q: string, k = 5) => request<{ passages: { document: string; text: string; score: number; cause_labels: string[] }[] }>(`/rag/search${qs({ q, k })}`),
  incidents: (p: { machine_id?: string; status?: string; severity?: string } = {}) => request<Incident[]>(`/incidents${qs(p)}`),
  createIncident: (machine_id: string, start: string, end: string, title?: string) => request<Incident>("/incidents", json("POST", { machine_id, start, end, title })),
  investigate: (incident_id: number) => request<InvestigationRun>("/investigations", json("POST", { incident_id })),
  investigations: (status?: string) => request<InvestigationSummary[]>(`/investigations${qs({ status })}`),
  investigation: (id: number) => request<Investigation>(`/investigations/${id}`),
  reportMarkdown: (id: number) => request<string>(`/reports/${id}/markdown`),
  graph: (machine_id?: string) => request<{ nodes: GraphNode[]; edges: GraphEdge[] }>(`/graph${qs({ machine_id })}`),
  graphStats: () => request<{ backend: string; nodes: number; edges: number; node_types: Record<string, number>; relationship_types: Record<string, number> }>("/graph/stats"),
  graphNode: (id: string) => request<{ node: GraphNode; outgoing: { rel: string; target: string; name: string }[]; incoming: { rel: string; source: string; name: string }[] }>(`/graph/node/${encodeURIComponent(id)}`),
  bayes: (evidence: Record<string, boolean | null>) => request<BayesResult>("/rca/bayesian", json("POST", { evidence })),
  rcaModel: () => request<{ disclaimer: string; causes: { cause: string; label: string; documented_prior: number; current_prior: number; rationale: string }[]; variables: { key: string; group: string; description: string; likelihoods: Record<string, number> }[]; likelihood_rationale: string }>("/rca/model"),
  feedback: (data: { investigation_id: number; verdict: "confirmed" | "rejected"; actual_cause?: string | null; notes?: string; action_taken?: string; reviewer?: string; update_priors?: boolean }) =>
    request<{ feedback: Feedback; prior_changes: { cause: string; old_prior: number; new_prior: number }[]; incident_status: string; priors_updated: boolean; note: string | null }>("/feedback", json("POST", data)),
  feedbackList: () => request<Feedback[]>("/feedback"),
  priors: () => request<Prior[]>("/priors"),
  priorHistory: () => request<PriorHistory[]>("/priors/history"),
  history: (p: { machine_id?: string; date_from?: string; date_to?: string; severity?: string; status?: string }) => request<Incident[]>(`/history${qs(p)}`),
};
