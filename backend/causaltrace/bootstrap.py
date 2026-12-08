"""Load the synthetic sample dataset so the app works immediately.

Steps: generate files if missing -> ingest sensors, logs, maintenance, documents
-> run anomaly detection (creates incidents) -> initialise priors -> build graph.
"""
from __future__ import annotations

import logging

from causaltrace import db
from causaltrace.config import get_settings

log = logging.getLogger(__name__)


def ensure_sample_files():
    out = get_settings().data_dir / "sample"
    if not (out / "sensor_readings.csv").exists() or not (out / "docs").exists():
        from causaltrace.data_gen.documents import write_documents
        from causaltrace.data_gen.synthetic import generate_sample_data

        log.info("Generating synthetic sample data in %s", out)
        generate_sample_data(out)
        write_documents(out / "docs")
    return out


def clear_all() -> None:
    from causaltrace.rag.store import get_store

    with db.get_conn() as conn:
        for t in ("sensor_readings", "log_events", "maintenance_events", "documents", "anomaly_results", "incidents",
                  "investigations", "evidence_records", "feedback", "prior_history", "bayes_priors", "datasets", "machines"):
            conn.execute(f"DELETE FROM {t}")
        conn.execute("DELETE FROM sqlite_sequence")  # restart ids at 1
    get_store().clear()


def load_sample_data(reset: bool = False) -> dict:
    from causaltrace.anomaly.detector import run_all
    from causaltrace.bayesian.priors import ensure_priors
    from causaltrace.data_gen.documents import DOCUMENTS
    from causaltrace.graph.builder import rebuild_graph
    from causaltrace.ingestion.service import ingest_document, ingest_tabular, register_known_machines

    db.init_db()
    if reset:
        clear_all()
    out = ensure_sample_files()
    register_known_machines()
    ingest_tabular("sensor", "sensor_readings.csv", (out / "sensor_readings.csv").read_bytes(), is_sample=True)
    ingest_tabular("log", "operational_logs.txt", (out / "operational_logs.txt").read_bytes(), is_sample=True)
    ingest_tabular("maintenance", "maintenance_log.csv", (out / "maintenance_log.csv").read_bytes(), is_sample=True)
    for d in DOCUMENTS:
        ingest_document(d["name"], (out / "docs" / d["name"]).read_bytes(), d["doc_type"], is_sample=True)
    results = run_all()
    ensure_priors()
    rebuild_graph()
    summary = {"machines": len(results), "anomalies": sum(r["anomalies"] for r in results),
               "incidents": sum(r.get("incidents_created", 0) for r in results), "documents": len(DOCUMENTS)}
    log.info("Sample data loaded: %s", summary)
    return summary


def bootstrap_if_empty() -> None:
    db.init_db()
    if get_settings().bootstrap_sample_data and not db.one("SELECT 1 AS x FROM machines LIMIT 1"):
        load_sample_data()
    else:
        from causaltrace.bayesian.priors import ensure_priors
        from causaltrace.graph.builder import rebuild_graph

        ensure_priors()
        rebuild_graph()
