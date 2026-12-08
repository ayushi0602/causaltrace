"""CausalTrace REST API (FastAPI). Run: uvicorn causaltrace.api.main:app --port 8000"""
from __future__ import annotations

import causaltrace  # noqa: F401  (OpenMP env vars before torch/faiss)

import json
import logging
import time
from contextlib import asynccontextmanager
from typing import Optional

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from causaltrace import db
from causaltrace.api.schemas import (
    AnomalyRunRequest, BayesianRequest, DatasetOut, FeedbackRequest, IncidentCreate, InvestigationRequest,
)
from causaltrace.config import get_settings
from causaltrace.logging_setup import setup_logging

log = logging.getLogger("causaltrace.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    from causaltrace.bootstrap import bootstrap_if_empty

    bootstrap_if_empty()
    # Load the embedding model in the background so the first investigation is not slow.
    import threading

    from causaltrace.rag.store import get_embedder

    threading.Thread(target=get_embedder, daemon=True).start()
    yield


app = FastAPI(title="CausalTrace API", version=causaltrace.__version__, lifespan=lifespan,
              description="Explainable root cause analysis: anomaly detection + knowledge graph + RAG + Bayesian ranking.")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","), allow_methods=["*"], allow_headers=["*"])


# ------------------------------------------------------------------ errors + logging
def _err(status: int, code: str, message: str, details=None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, "details": details}})


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException):
    return _err(exc.status_code, {404: "not_found", 409: "conflict", 413: "too_large"}.get(exc.status_code, "bad_request"), str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    details = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
    return _err(422, "validation_error", "Request validation failed", details)


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return _err(500, "internal_error", f"{type(exc).__name__}: {exc}")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        log.info("%s %s -> %d (%.0f ms)", request.method, request.url.path, response.status_code, (time.perf_counter() - t0) * 1000)
    return response


def _bad(msg: str, status: int = 400):
    raise HTTPException(status_code=status, detail=msg)


async def _read_upload(file: UploadFile) -> bytes:
    content = await file.read()
    limit = get_settings().max_upload_mb * 1024 * 1024
    if len(content) > limit:
        _bad(f"File too large (max {get_settings().max_upload_mb} MB)", 413)
    if not content:
        _bad("Uploaded file is empty")
    return content


# ------------------------------------------------------------------ meta
@app.get("/api/health")
def health():
    from causaltrace.graph.builder import get_graph
    from causaltrace.rag.store import get_store

    return {"status": "ok", "version": causaltrace.__version__, "graph_backend": get_graph().backend,
            "indexed_chunks": len(get_store()), "llm": "none (extractive / rule-based mode)"}


@app.get("/api/meta")
def meta():
    from causaltrace.bayesian.spec import CAUSES, VARIABLES
    from causaltrace.knowledge import ERROR_CODES, SYMPTOMS, cause_label

    return {"causes": [{"key": c, "label": cause_label(c)} for c in CAUSES],
            "symptoms": [{"key": k, "label": v} for k, v in SYMPTOMS.items()],
            "error_codes": [{"code": k, "description": v["description"]} for k, v in ERROR_CODES.items()],
            "evidence_variables": [{"key": k, "group": g, "description": d} for k, (g, d) in VARIABLES.items()]}


# ------------------------------------------------------------------ datasets + documents
@app.get("/api/datasets", response_model=list[DatasetOut])
def list_datasets():
    return db.rows("SELECT * FROM datasets ORDER BY id DESC")


@app.post("/api/datasets/upload")
async def upload_dataset(kind: str = Form(...), file: UploadFile = File(...)):
    from causaltrace.anomaly.detector import run_for_machine
    from causaltrace.graph.builder import rebuild_graph
    from causaltrace.ingestion.service import IngestionError, ingest_tabular

    if kind not in ("sensor", "log", "maintenance"):
        _bad("kind must be one of: sensor, log, maintenance")
    content = await _read_upload(file)
    try:
        ds = ingest_tabular(kind, file.filename or "upload", content)
    except IngestionError as exc:
        _bad(str(exc), 422)
    detection = [run_for_machine(m) for m in ds["machines"]] if kind == "sensor" else []
    rebuild_graph()
    return {"dataset": ds, "anomaly_detection": [{k: v for k, v in d.items() if k != "episodes"} for d in detection]}


@app.post("/api/datasets/reset-sample")
def reset_sample():
    from causaltrace.bootstrap import load_sample_data

    return {"status": "reloaded", "summary": load_sample_data(reset=True)}


@app.get("/api/documents")
def list_documents():
    docs = db.rows("SELECT * FROM documents ORDER BY is_sample DESC, name")
    for d in docs:
        d["mentioned_causes"] = json.loads(d["mentioned_causes"])
    return docs


@app.post("/api/documents/upload")
async def upload_document(file: UploadFile = File(...), doc_type: str = Form("uploaded")):
    from causaltrace.graph.builder import rebuild_graph
    from causaltrace.ingestion.service import IngestionError, ingest_document

    content = await _read_upload(file)
    try:
        doc = ingest_document(file.filename or "document.txt", content, doc_type[:40])
    except IngestionError as exc:
        _bad(str(exc), 422)
    rebuild_graph()
    doc["mentioned_causes"] = json.loads(doc["mentioned_causes"])
    return doc


@app.get("/api/rag/search")
def rag_search(q: str = Query(..., min_length=2, max_length=500), k: int = Query(5, ge=1, le=20)):
    from causaltrace.knowledge import cause_label
    from causaltrace.rag.store import get_store

    hits = get_store().search(q, k)
    for h in hits:
        h["cause_labels"] = [cause_label(c) for c in h["causes"]]
    return {"query": q, "passages": hits}


# ------------------------------------------------------------------ machines + sensors + anomalies
@app.get("/api/machines")
def list_machines():
    from causaltrace.feedback.analytics import dashboard

    return dashboard()["machines"]


@app.get("/api/machines/{machine_id}")
def machine_detail(machine_id: str):
    from causaltrace.graph.builder import get_graph
    from causaltrace.graph.queries import machine_components

    m = db.one("SELECT * FROM machines WHERE machine_id=?", (machine_id,))
    if not m:
        _bad(f"Machine {machine_id} not found", 404)
    m["components"] = machine_components(get_graph(), machine_id)
    m["stats"] = db.one("SELECT COUNT(*) AS readings, MIN(timestamp) AS first, MAX(timestamp) AS last FROM sensor_readings WHERE machine_id=?", (machine_id,))
    m["anomalies"] = db.one("SELECT COUNT(*) AS n FROM anomaly_results WHERE machine_id=? AND is_anomaly=1", (machine_id,))["n"]
    m["incidents"] = db.rows("SELECT * FROM incidents WHERE machine_id=? ORDER BY start_ts DESC", (machine_id,))
    m["maintenance"] = db.rows("SELECT * FROM maintenance_events WHERE machine_id=? ORDER BY date DESC LIMIT 15", (machine_id,))
    m["error_events"] = db.rows("SELECT * FROM log_events WHERE machine_id=? AND error_code IS NOT NULL ORDER BY timestamp DESC LIMIT 15", (machine_id,))
    return m


@app.get("/api/machines/{machine_id}/sensors")
def machine_sensors(machine_id: str, start: Optional[str] = None, end: Optional[str] = None,
                    max_points: int = Query(1500, ge=50, le=10000)):
    if not db.one("SELECT 1 AS x FROM machines WHERE machine_id=?", (machine_id,)):
        _bad(f"Machine {machine_id} not found", 404)
    sql = ("SELECT s.timestamp, s.temperature, s.pressure, s.vibration, s.speed, a.score, a.is_anomaly, a.contributions"
           " FROM sensor_readings s LEFT JOIN anomaly_results a ON a.machine_id=s.machine_id AND a.timestamp=s.timestamp"
           " WHERE s.machine_id=?")
    params: list = [machine_id]
    if start:
        sql += " AND s.timestamp >= ?"
        params.append(start)
    if end:
        sql += " AND s.timestamp <= ?"
        params.append(end + " 23:59:59" if len(end) == 10 else end)
    rows = db.rows(sql + " ORDER BY s.timestamp", params)
    total = len(rows)
    step = max(1, -(-total // max_points))
    out = [r for i, r in enumerate(rows) if i % step == 0 or r["is_anomaly"]]
    for r in out:
        r["contributions"] = json.loads(r["contributions"]) if r["is_anomaly"] and r["contributions"] else None
    return {"machine_id": machine_id, "total_points": total, "returned_points": len(out), "downsample_step": step, "points": out}


@app.post("/api/anomalies/run")
def run_anomalies(req: AnomalyRunRequest):
    from causaltrace.anomaly.detector import run_all, run_for_machine

    if req.machine_id:
        if not db.one("SELECT 1 AS x FROM machines WHERE machine_id=?", (req.machine_id,)):
            _bad(f"Machine {req.machine_id} not found", 404)
        results = [run_for_machine(req.machine_id)]
    else:
        results = run_all()
    return {"method": "Isolation Forest per machine (unsupervised)", "contamination": get_settings().anomaly_contamination,
            "results": results}


@app.get("/api/anomalies/episodes")
def anomaly_episodes(machine_id: str):
    from causaltrace.anomaly.detector import detect, find_episodes
    from causaltrace.anomaly.preprocess import load_sensor_frame

    df = load_sensor_frame(machine_id)
    if len(df) < 20:
        _bad(f"Not enough sensor data for {machine_id}", 404)
    return find_episodes(detect(df))


# ------------------------------------------------------------------ incidents + investigations
@app.get("/api/incidents")
def list_incidents(machine_id: Optional[str] = None, status: Optional[str] = None, severity: Optional[str] = None):
    from causaltrace.feedback.analytics import incident_history

    return incident_history(machine_id=machine_id, status=status, severity=severity)


@app.post("/api/incidents")
def create_incident(req: IncidentCreate):
    from causaltrace.workflow.pipeline import create_manual_incident

    try:
        iid = create_manual_incident(req.machine_id, str(req.start), str(req.end), req.title)
    except ValueError as exc:
        _bad(str(exc), 422)
    return db.one("SELECT * FROM incidents WHERE id=?", (iid,))


@app.get("/api/incidents/{incident_id}")
def get_incident(incident_id: int):
    inc = db.one("SELECT * FROM incidents WHERE id=?", (incident_id,))
    if not inc:
        _bad(f"Incident {incident_id} not found", 404)
    inc["investigations"] = db.rows("SELECT id, created_at, status, top_cause, top_posterior FROM investigations WHERE incident_id=? ORDER BY id DESC", (incident_id,))
    return inc


@app.post("/api/investigations")
def start_investigation(req: InvestigationRequest):
    from causaltrace.workflow.pipeline import WorkflowError, create_manual_incident, run_investigation

    iid = req.incident_id
    if iid is None:
        try:
            iid = create_manual_incident(req.machine_id, str(req.start), str(req.end))  # type: ignore[arg-type]
        except ValueError as exc:
            _bad(str(exc), 422)
    elif not db.one("SELECT 1 AS x FROM incidents WHERE id=?", (iid,)):
        _bad(f"Incident {iid} not found", 404)
    try:
        return run_investigation(iid)
    except WorkflowError as exc:
        return _err(500, "workflow_failed", str(exc), exc.steps)


def _investigation(inv_id: int) -> dict:
    inv = db.one("SELECT * FROM investigations WHERE id=?", (inv_id,))
    if not inv:
        _bad(f"Investigation {inv_id} not found", 404)
    inv["steps"] = json.loads(inv["steps"])
    inv["report"] = json.loads(inv["report"])
    inv["feedback"] = db.one("SELECT * FROM feedback WHERE investigation_id=?", (inv_id,))
    inv["evidence_records"] = db.rows("SELECT * FROM evidence_records WHERE investigation_id=?", (inv_id,))
    return inv


@app.get("/api/investigations")
def list_investigations(status: Optional[str] = None):
    sql = ("SELECT inv.id, inv.incident_id, inv.machine_id, inv.created_at, inv.status, inv.top_cause, inv.top_posterior,"
           " i.title, i.severity, i.start_ts, i.end_ts FROM investigations inv JOIN incidents i ON i.id = inv.incident_id")
    params = []
    if status:
        sql += " WHERE inv.status = ?"
        params.append(status)
    from causaltrace.knowledge import cause_label

    out = db.rows(sql + " ORDER BY inv.id DESC", params)
    for r in out:
        r["top_cause_label"] = cause_label(r["top_cause"])
    return out


@app.get("/api/investigations/{inv_id}")
def get_investigation(inv_id: int):
    return _investigation(inv_id)


# ------------------------------------------------------------------ reports
@app.get("/api/reports")
def list_reports():
    return list_investigations()


@app.get("/api/reports/{inv_id}")
def get_report(inv_id: int):
    inv = _investigation(inv_id)
    return {"investigation_id": inv_id, "created_at": inv["created_at"], "status": inv["status"], "feedback": inv["feedback"], **inv["report"]}


@app.get("/api/reports/{inv_id}/markdown", response_class=PlainTextResponse)
def get_report_markdown(inv_id: int):
    from causaltrace.workflow.report import report_to_markdown

    inv = _investigation(inv_id)
    md = report_to_markdown(inv["report"], inv_id, inv["created_at"])
    if inv["feedback"]:
        f = inv["feedback"]
        md += f"\n## Human review\n- Verdict: **{f['verdict']}** · actual cause: {f['actual_cause'] or 'not given'} · action: {f['action_taken'] or '-'} · notes: {f['notes'] or '-'}\n"
    return md


# ------------------------------------------------------------------ graph
@app.get("/api/graph")
def graph(machine_id: Optional[str] = None, labels: Optional[str] = None):
    from causaltrace.graph.builder import get_graph
    from causaltrace.graph.queries import subgraph

    return subgraph(get_graph(), machine_id, labels.split(",") if labels else None)


@app.get("/api/graph/stats")
def graph_stats():
    from causaltrace.graph.builder import get_graph

    return get_graph().stats()


@app.get("/api/graph/node/{node_id:path}")
def graph_node(node_id: str):
    from causaltrace.graph.builder import get_graph
    from causaltrace.graph.queries import neighbourhood

    res = neighbourhood(get_graph(), node_id)
    if not res:
        _bad(f"Node {node_id} not found", 404)
    return res


@app.get("/api/graph/causes")
def graph_causes(symptoms: str = "", codes: str = "", machine_id: Optional[str] = None):
    from causaltrace.graph.builder import get_graph
    from causaltrace.graph.queries import candidate_causes

    sym = [s for s in symptoms.split(",") if s]
    cds = [c.upper() for c in codes.split(",") if c]
    if not sym and not cds:
        _bad("Provide at least one symptom or error code")
    return candidate_causes(get_graph(), sym, cds, machine_id)


# ------------------------------------------------------------------ bayesian
@app.get("/api/rca/model")
def rca_model():
    from causaltrace.bayesian.priors import current_priors
    from causaltrace.bayesian.spec import CAUSES, LIKELIHOOD_RATIONALE, LIKELIHOODS, PRIOR_RATIONALE, PRIORS, VARIABLES
    from causaltrace.knowledge import cause_label

    cur = current_priors()
    return {"disclaimer": "Illustrative, hand-specified probabilities; not validated industrial probabilities.",
            "causes": [{"cause": c, "label": cause_label(c), "documented_prior": PRIORS[c], "current_prior": round(cur[c], 4),
                        "rationale": PRIOR_RATIONALE[c]} for c in CAUSES],
            "variables": [{"key": k, "group": g, "description": d, "likelihoods": LIKELIHOODS[k]} for k, (g, d) in VARIABLES.items()],
            "likelihood_rationale": LIKELIHOOD_RATIONALE}


@app.post("/api/rca/bayesian")
def rca_bayesian(req: BayesianRequest):
    from causaltrace.bayesian.model import rank_causes
    from causaltrace.bayesian.priors import current_priors
    from causaltrace.bayesian.spec import PRIORS

    return rank_causes(req.evidence, current_priors() if req.use_current_priors else PRIORS)


# ------------------------------------------------------------------ feedback + history + analytics
@app.post("/api/feedback")
def post_feedback(req: FeedbackRequest):
    from causaltrace.feedback.service import FeedbackError, submit_feedback

    try:
        return submit_feedback(**req.model_dump())
    except FeedbackError as exc:
        _bad(str(exc), exc.status_code)


@app.get("/api/feedback")
def list_feedback():
    from causaltrace.knowledge import cause_label

    out = db.rows("SELECT f.*, i.machine_id, i.title FROM feedback f JOIN incidents i ON i.id=f.incident_id ORDER BY f.id DESC")
    for r in out:
        r["suggested_label"] = cause_label(r["suggested_cause"])
        r["actual_label"] = cause_label(r["actual_cause"]) if r["actual_cause"] else None
    return out


@app.get("/api/priors")
def priors():
    from causaltrace.bayesian.priors import current_priors
    from causaltrace.bayesian.spec import PRIORS
    from causaltrace.knowledge import cause_label

    cur = current_priors()
    return [{"cause": c, "label": cause_label(c), "documented_prior": PRIORS[c], "current_prior": round(v, 4)} for c, v in cur.items()]


@app.get("/api/priors/history")
def prior_history():
    from causaltrace.knowledge import cause_label

    out = db.rows("SELECT * FROM prior_history ORDER BY id DESC LIMIT 500")
    for r in out:
        r["label"] = cause_label(r["cause"])
    return out


@app.get("/api/history")
def history(machine_id: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None,
            severity: Optional[str] = None, status: Optional[str] = None):
    from causaltrace.feedback.analytics import incident_history

    for v in (date_from, date_to):
        if v:
            try:
                pd.Timestamp(v)
            except ValueError:
                _bad(f"Invalid date '{v}'", 422)
    return incident_history(machine_id, date_from, date_to, severity, status)


@app.get("/api/analytics/dashboard")
def analytics_dashboard():
    from causaltrace.feedback.analytics import dashboard

    return dashboard()
