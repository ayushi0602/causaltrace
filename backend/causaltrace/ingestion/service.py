"""Ingestion service: validate files with `parsers`, then store them in SQLite."""
from __future__ import annotations

import logging

import pandas as pd

from causaltrace import db
from causaltrace.ingestion.parsers import (
    IngestionError, ParseResult, extract_document_text, parse_log_csv, parse_log_text,
    parse_maintenance_csv, parse_sensor_csv,
)
from causaltrace.knowledge import MACHINES, categorize_maintenance, components_for

log = logging.getLogger(__name__)
KINDS = ("sensor", "log", "maintenance")


def register_known_machines() -> None:
    with db.get_conn() as conn:
        for m in MACHINES:
            conn.execute(
                "INSERT OR IGNORE INTO machines (machine_id, name, machine_type, location, components) VALUES (?,?,?,?,?)",
                (m["machine_id"], m["name"], m["machine_type"], m["location"], db.dumps(components_for(m["machine_type"]))),
            )


def ensure_machines(machine_ids) -> list[str]:
    """Register unknown machine IDs as 'generic' machines. Returns the newly added IDs."""
    known = {r["machine_id"] for r in db.rows("SELECT machine_id FROM machines")}
    new = sorted(set(machine_ids) - known)
    with db.get_conn() as conn:
        for mid in new:
            conn.execute(
                "INSERT INTO machines (machine_id, name, machine_type, location, components) VALUES (?,?,?,?,?)",
                (mid, f"Machine {mid}", "generic", "Unknown (from upload)", db.dumps(components_for("generic"))),
            )
    return new


def _record(name: str, kind: str, filename: str, accepted: int, rejected: int, status: str, message: str,
            is_sample: bool) -> dict:
    ds_id = db.execute(
        "INSERT INTO datasets (name, kind, filename, rows_accepted, rows_rejected, status, message, is_sample, uploaded_at)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (name, kind, filename, accepted, rejected, status, message, int(is_sample), db.now_iso()),
    )
    return db.one("SELECT * FROM datasets WHERE id=?", (ds_id,))  # type: ignore[return-value]


def _store_logs(df: pd.DataFrame, ds_id: int) -> None:
    with db.get_conn() as conn:
        conn.executemany(
            "INSERT INTO log_events (machine_id, timestamp, level, error_code, message, dataset_id) VALUES (?,?,?,?,?,?)",
            [(r.machine_id, pd.Timestamp(r.timestamp).strftime("%Y-%m-%d %H:%M:%S"), r.level,
              r.error_code if isinstance(r.error_code, str) else None, r.message, ds_id) for r in df.itertuples()],
        )


def _store_maintenance(df: pd.DataFrame, ds_id: int) -> None:
    with db.get_conn() as conn:
        conn.executemany(
            "INSERT INTO maintenance_events (machine_id, date, component, action, notes, source, dataset_id) VALUES (?,?,?,?,?,?,?)",
            [(r.machine_id, pd.Timestamp(r.date).strftime("%Y-%m-%d"), r.component, r.action,
              getattr(r, "notes", "") or "", "log", ds_id) for r in df.itertuples()],
        )


def ingest_tabular(kind: str, filename: str, content: bytes, is_sample: bool = False) -> dict:
    """Validate and store a sensor / log / maintenance file. Failures are recorded, then re-raised."""
    if kind not in KINDS:
        raise IngestionError(f"Unknown dataset kind '{kind}'; use one of {KINDS}")
    try:
        if kind == "sensor":
            if not filename.lower().endswith(".csv"):
                raise IngestionError("Sensor data must be a .csv file.")
            res: ParseResult = parse_sensor_csv(content)
        elif kind == "log":
            if filename.lower().endswith(".csv"):
                res = parse_log_csv(content)
            elif filename.lower().endswith((".txt", ".log")):
                res = parse_log_text(content.decode("utf-8", errors="replace"))
            else:
                raise IngestionError("Logs must be .txt, .log or .csv files.")
        else:
            if not filename.lower().endswith(".csv"):
                raise IngestionError("Maintenance logs must be a .csv file.")
            res = parse_maintenance_csv(content)
    except IngestionError as exc:
        _record(filename, kind, filename, 0, 0, "failed", str(exc), is_sample)
        raise

    new_machines = ensure_machines(res.frame["machine_id"].unique())
    msg_parts = list(res.warnings)
    if new_machines:
        msg_parts.append(f"Registered new machine(s): {', '.join(new_machines)}")
    ds = _record(filename, kind, filename, res.accepted, res.rejected, "ingested", " ".join(msg_parts) or "OK", is_sample)

    if kind == "sensor":
        f = res.frame.copy()
        f["timestamp"] = f["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
        with db.get_conn() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO sensor_readings (machine_id, timestamp, temperature, pressure, vibration, speed, dataset_id)"
                " VALUES (?,?,?,?,?,?,?)",
                [(r.machine_id, r.timestamp, *(None if pd.isna(v) else float(v) for v in
                  (r.temperature, r.pressure, r.vibration, r.speed)), ds["id"]) for r in f.itertuples()],
            )
        if res.log_events is not None:
            _store_logs(res.log_events, ds["id"])
        if res.maintenance is not None:
            _store_maintenance(res.maintenance, ds["id"])
    elif kind == "log":
        _store_logs(res.frame, ds["id"])
    else:
        _store_maintenance(res.frame, ds["id"])
    log.info("Ingested %s file %s: %d rows accepted, %d rejected", kind, filename, res.accepted, res.rejected)
    ds["machines"] = sorted(res.frame["machine_id"].unique().tolist())
    return ds


def ingest_document(filename: str, content: bytes, doc_type: str = "uploaded", is_sample: bool = False) -> dict:
    """Extract text, chunk + embed into FAISS and record the document."""
    from causaltrace.rag.store import get_store

    try:
        text, pages = extract_document_text(filename, content)
    except IngestionError as exc:
        _record(filename, "document", filename, 0, 0, "failed", str(exc), is_sample)
        raise
    if db.one("SELECT id FROM documents WHERE name=?", (filename,)):
        get_store().remove_document(filename)
        db.execute("DELETE FROM documents WHERE name=?", (filename,))
    n_chunks, causes = get_store().add_document(filename, text, doc_type)
    db.execute(
        "INSERT INTO documents (name, doc_type, pages, chunks, mentioned_causes, is_sample, uploaded_at) VALUES (?,?,?,?,?,?,?)",
        (filename, doc_type, pages, n_chunks, db.dumps(causes), int(is_sample), db.now_iso()),
    )
    _record(filename, "document", filename, n_chunks, 0, "ingested", f"{pages} page(s), {n_chunks} chunk(s) indexed", is_sample)
    return db.one("SELECT * FROM documents WHERE name=?", (filename,))  # type: ignore[return-value]


def add_feedback_maintenance(machine_id: str, date: str, component: str, action: str, notes: str) -> None:
    """Maintenance actions recorded through human feedback are stored like log entries (source=feedback)."""
    db.execute(
        "INSERT INTO maintenance_events (machine_id, date, component, action, notes, source) VALUES (?,?,?,?,?,?)",
        (machine_id, date, component, action, notes, "feedback"),
    )


__all__ = ["ingest_tabular", "ingest_document", "register_known_machines", "ensure_machines",
           "add_feedback_maintenance", "categorize_maintenance", "IngestionError"]
