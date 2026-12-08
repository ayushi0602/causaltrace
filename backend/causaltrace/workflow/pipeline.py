"""LangGraph investigation workflow.

    select_incident → sensor_readings → anomaly_detection → error_codes_events
    → rag_documents → graph_query → bayesian_ranking → diagnostic_report → human_review

Each node returns its outputs plus one entry for `steps` (status, timing,
summary, intermediate output), so the UI can show what every stage produced.
"""
from __future__ import annotations

import json
import logging
import operator
import time
from datetime import timedelta
from typing import Annotated, Any, Callable, TypedDict

import numpy as np
import pandas as pd
from langgraph.graph import END, StateGraph

from causaltrace import db
from causaltrace.anomaly.preprocess import load_sensor_frame
from causaltrace.bayesian.evidence import collect_evidence
from causaltrace.bayesian.model import rank_causes
from causaltrace.bayesian.priors import current_priors
from causaltrace.graph.builder import get_graph
from causaltrace.graph.queries import candidate_causes, machine_components
from causaltrace.knowledge import SENSORS, SYMPTOMS
from causaltrace.rag.retriever import retrieve_evidence
from causaltrace.workflow.report import build_report, fmt_p

log = logging.getLogger(__name__)


class WorkflowError(RuntimeError):
    def __init__(self, message: str, steps: list[dict]):
        super().__init__(message)
        self.steps = steps


class InvestigationState(TypedDict, total=False):
    incident_id: int
    incident: dict
    machine: dict
    components: list[dict]
    sensors: dict
    anomalies: dict
    evidence: dict
    documents: dict
    graph_candidates: list[dict]
    bayes: dict
    report: dict
    investigation_id: int
    steps: Annotated[list[dict], operator.add]


STEP_NAMES = {
    "select_incident": "1. Incident / machine selection",
    "sensor_readings": "2. Sensor readings",
    "anomaly_detection": "3. Anomaly detection",
    "error_codes_events": "4. Error codes & events",
    "rag_documents": "5. Document retrieval (RAG)",
    "graph_query": "6. Knowledge graph query",
    "bayesian_ranking": "7. Bayesian root cause ranking",
    "diagnostic_report": "8. Diagnostic report",
    "human_review": "9. Human review",
}


def _step(key: str, fn: Callable[[InvestigationState], tuple[dict, str, Any]], final_status: str = "completed"):
    """Wrap a node: time it and append a step record. On error, record the failure and stop."""
    def node(state: InvestigationState) -> dict:
        t0 = time.perf_counter()
        try:
            updates, summary, output = fn(state)
        except Exception as exc:
            log.exception("Workflow step %s failed", key)
            failed = {"key": key, "name": STEP_NAMES[key], "status": "failed", "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                      "summary": f"Failed: {exc}", "output": None}
            raise WorkflowError(f"Step '{STEP_NAMES[key]}' failed: {exc}", (state.get("steps") or []) + [failed]) from exc
        rec = {"key": key, "name": STEP_NAMES[key], "status": final_status,
               "duration_ms": round((time.perf_counter() - t0) * 1000, 1), "summary": summary, "output": output}
        return {**updates, "steps": [rec]}
    return node


# ---------------------------------------------------------------- nodes
def select_incident(state):
    inc = db.one("SELECT * FROM incidents WHERE id=?", (state["incident_id"],))
    if not inc:
        raise ValueError(f"Incident {state['incident_id']} not found")
    m = db.one("SELECT * FROM machines WHERE machine_id=?", (inc["machine_id"],))
    if not m:
        raise ValueError(f"Machine {inc['machine_id']} not registered")
    m["components"] = json.loads(m["components"])
    comps = machine_components(get_graph(), m["machine_id"])
    return ({"incident": inc, "machine": m, "components": comps},
            f"Incident #{inc['id']} on {m['machine_id']} ({m['name']}), {inc['start_ts']} → {inc['end_ts']}",
            {"incident": inc, "machine": {k: m[k] for k in ("machine_id", "name", "machine_type", "location")}, "components": comps})


def sensor_readings(state):
    inc = state["incident"]
    hist = load_sensor_frame(inc["machine_id"])
    if hist.empty:
        raise ValueError("No sensor readings stored for this machine")
    win = hist[(hist.timestamp >= pd.Timestamp(inc["start_ts"])) & (hist.timestamp <= pd.Timestamp(inc["end_ts"]))]
    stats = {}
    for s in SENSORS:
        base = hist[s].median()
        w = win[s]
        stats[s] = {"baseline_median": None if pd.isna(base) else round(float(base), 2),
                    "window_mean": None if w.notna().sum() == 0 else round(float(w.mean()), 2),
                    "window_min": None if w.notna().sum() == 0 else round(float(w.min()), 2),
                    "window_max": None if w.notna().sum() == 0 else round(float(w.max()), 2),
                    "missing_readings": int(w.isna().sum())}
    summ = {"readings_in_window": len(win), "history_readings": len(hist), "per_sensor": stats}
    changed = [s for s in SENSORS if stats[s]["window_mean"] is not None and stats[s]["baseline_median"]
               and abs(stats[s]["window_mean"] - stats[s]["baseline_median"]) / abs(stats[s]["baseline_median"]) > 0.05]
    return ({"sensors": summ}, f"{len(win)} readings in window; mean shifted >5% for: {', '.join(changed) or 'none'}", summ)


def anomaly_detection(state):
    inc = state["incident"]
    rows = db.rows("SELECT timestamp, score, is_anomaly, contributions FROM anomaly_results WHERE machine_id=? AND timestamp BETWEEN ? AND ?",
                   (inc["machine_id"], inc["start_ts"], inc["end_ts"]))
    if not rows:
        from causaltrace.anomaly.detector import run_for_machine
        run_for_machine(inc["machine_id"])
        rows = db.rows("SELECT timestamp, score, is_anomaly, contributions FROM anomaly_results WHERE machine_id=? AND timestamp BETWEEN ? AND ?",
                       (inc["machine_id"], inc["start_ts"], inc["end_ts"]))
    anom = [r for r in rows if r["is_anomaly"]]
    contrib: dict[str, float] = {}
    for r in anom:
        for k, v in json.loads(r["contributions"]).items():
            contrib[k] = contrib.get(k, 0) + v / max(1, len(anom))
    from causaltrace.anomaly.preprocess import FEATURE_LABEL
    top = [FEATURE_LABEL[k] for k, v in sorted(contrib.items(), key=lambda kv: -kv[1]) if v > 0.05][:3]
    ev = collect_evidence(inc["machine_id"], inc["start_ts"], inc["end_ts"])
    sym = {k: v for k, v in ev["items"].items() if k in SYMPTOMS}
    out = {"readings": len(rows), "anomaly_count": len(anom),
           "peak_score": round(max((r["score"] for r in rows), default=0.0), 4),
           "mean_contributions": {k: round(v, 3) for k, v in contrib.items()}, "top_parameters": top,
           "symptoms": sym, "method": "Isolation Forest (per machine) + robust z-score symptom rules"}
    observed = [SYMPTOMS[k] for k, v in sym.items() if v["value"]]
    return ({"anomalies": out, "evidence": ev},
            f"{len(anom)}/{len(rows)} readings anomalous; symptoms: {', '.join(observed) or 'none'}", out)


def error_codes_events(state):
    ev = state["evidence"]
    codes = {k: v for k, v in ev["items"].items() if k.startswith("code_")}
    maint = {k: v for k, v in ev["items"].items() if k in ("lubrication_overdue", "cooling_service_overdue", "recent_valve_seal_work", "bearing_age_high")}
    present = [k.replace("code_", "") for k, v in codes.items() if v["value"]]
    flags = [k for k, v in maint.items() if v["value"]]
    out = {"error_codes": codes, "log_events": ev["log_events"][:40], "maintenance_evidence": maint,
           "maintenance_history": ev["maintenance_history"]}
    return ({}, f"Codes in window: {', '.join(present) or 'none'}; maintenance flags: {', '.join(flags) or 'none'}", out)


def _observed(state, prefix: str | None = None, keys=None) -> list[str]:
    items = state["evidence"]["items"]
    if prefix:
        return [k.replace(prefix, "") for k, v in items.items() if k.startswith(prefix) and v["value"]]
    return [k for k, v in items.items() if k in keys and v["value"]]


def rag_documents(state):
    symptoms, codes = _observed(state, keys=SYMPTOMS), _observed(state, prefix="code_")
    res = retrieve_evidence(symptoms, codes, state["machine"]["machine_type"])
    docs = sorted({p["document"] for p in res["passages"]})
    return ({"documents": res}, f"{len(res['passages'])} passages from {len(docs)} document(s)", res)


def graph_query(state):
    symptoms, codes = _observed(state, keys=SYMPTOMS), _observed(state, prefix="code_")
    cands = candidate_causes(get_graph(), symptoms, codes, state["machine"]["machine_id"])
    return ({"graph_candidates": cands}, f"{len(cands)} candidate cause(s) reachable from {len(symptoms)} symptom(s) and {len(codes)} code(s)",
            {"symptoms": symptoms, "error_codes": codes, "candidates": cands, "backend": get_graph().backend})


def bayesian_ranking(state):
    ev = {k: v["value"] for k, v in state["evidence"]["items"].items()}
    priors = current_priors()
    res = rank_causes(ev, priors)
    res["priors_source"] = "current priors (documented priors updated by recorded human feedback)"
    top = res["ranking"][0]
    return ({"bayes": res}, f"Top: {top['label']} {fmt_p(top['posterior'])} (prior {top['prior']:.2f}); {len(res['observed'])} observed, "
                            f"{len(res['missing'])} missing", res)


def diagnostic_report(state):
    rep = build_report(state)
    return ({"report": rep}, f"Report with {len(rep['top_causes'])} ranked causes, {len(rep['document_evidence'])} passages, "
                             f"{len(rep['recommended_actions'])} actions", {"sections": list(rep.keys())})


def human_review(state):
    inc, rep, bayes = state["incident"], state["report"], state["bayes"]
    inv_id = db.execute(
        "INSERT INTO investigations (incident_id, machine_id, created_at, status, top_cause, top_posterior, steps, report) VALUES (?,?,?,?,?,?,?,?)",
        (inc["id"], inc["machine_id"], db.now_iso(), "awaiting_review", bayes["top_cause"], bayes["top_posterior"], "[]", db.dumps(rep)),
    )
    with db.get_conn() as conn:
        conn.executemany(
            "INSERT INTO evidence_records (investigation_id, evidence_key, value, source, detail) VALUES (?,?,?,?,?)",
            [(inv_id, k, "missing" if v["value"] is None else str(bool(v["value"])).lower(), v.get("source", ""), v.get("detail"))
             for k, v in state["evidence"]["items"].items()],
        )
        conn.execute("UPDATE incidents SET status='investigated' WHERE id=? AND status='open'", (inc["id"],))
    out = {"investigation_id": inv_id, "review_status": "awaiting_review",
           "instructions": "Confirm or reject the top cause, select the actual cause and record the action taken on the Feedback page."}
    return ({"investigation_id": inv_id}, f"Investigation #{inv_id} saved; awaiting engineer review", out)


def build_workflow():
    wf = StateGraph(InvestigationState)
    order = ["select_incident", "sensor_readings", "anomaly_detection", "error_codes_events", "rag_documents",
             "graph_query", "bayesian_ranking", "diagnostic_report", "human_review"]
    fns = {"select_incident": select_incident, "sensor_readings": sensor_readings, "anomaly_detection": anomaly_detection,
           "error_codes_events": error_codes_events, "rag_documents": rag_documents, "graph_query": graph_query,
           "bayesian_ranking": bayesian_ranking, "diagnostic_report": diagnostic_report, "human_review": human_review}
    for k in order:
        wf.add_node(k, _step(k, fns[k], "awaiting_review" if k == "human_review" else "completed"))
    wf.set_entry_point(order[0])
    for a, b in zip(order, order[1:]):
        wf.add_edge(a, b)
    wf.add_edge(order[-1], END)
    return wf.compile()


_APP = None


def run_investigation(incident_id: int) -> dict:
    global _APP
    if _APP is None:
        _APP = build_workflow()
    final = _APP.invoke({"incident_id": incident_id, "steps": []})
    steps = _json_safe(final["steps"])
    db.execute("UPDATE investigations SET steps=? WHERE id=?", (db.dumps(steps), final["investigation_id"]))
    return {"investigation_id": final["investigation_id"], "incident_id": incident_id, "steps": steps, "report": final["report"]}


def create_manual_incident(machine_id: str, start: str, end: str, title: str | None = None) -> int:
    """An engineer can investigate any window, not only auto-detected episodes."""
    st, en = pd.Timestamp(start), pd.Timestamp(end)
    if en <= st:
        raise ValueError("end must be after start")
    if en - st > timedelta(days=3):
        raise ValueError("Investigation window must be at most 3 days")
    m = db.one("SELECT name FROM machines WHERE machine_id=?", (machine_id,))
    if not m:
        raise ValueError(f"Unknown machine {machine_id}")
    a = db.one("SELECT COUNT(*) AS n, MAX(score) AS peak FROM anomaly_results WHERE machine_id=? AND is_anomaly=1 AND timestamp BETWEEN ? AND ?",
               (machine_id, str(st), str(en)))
    n = a["n"] or 0
    return db.execute(
        "INSERT INTO incidents (machine_id, title, start_ts, end_ts, severity, status, anomaly_count, peak_score, source, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (machine_id, title or f"Manual investigation on {m['name']}", st.strftime("%Y-%m-%d %H:%M:%S"), en.strftime("%Y-%m-%d %H:%M:%S"),
         "high" if n >= 36 else "medium" if n >= 12 else "low", "open", n, a["peak"] or 0.0, "manual", db.now_iso()),
    )


def _json_safe(obj):
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    return obj
