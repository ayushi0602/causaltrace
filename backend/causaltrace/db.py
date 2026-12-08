"""SQLite storage. Plain sqlite3 so every query is visible and easy to explain."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from causaltrace.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS machines (
    machine_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    machine_type TEXT NOT NULL,
    location TEXT,
    components TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,              -- sensor | log | maintenance | document
    filename TEXT NOT NULL,
    rows_accepted INTEGER NOT NULL DEFAULT 0,
    rows_rejected INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,            -- ingested | failed
    message TEXT,
    is_sample INTEGER NOT NULL DEFAULT 0,
    uploaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sensor_readings (
    machine_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    temperature REAL, pressure REAL, vibration REAL, speed REAL,
    dataset_id INTEGER,
    PRIMARY KEY (machine_id, timestamp)
);
CREATE TABLE IF NOT EXISTS log_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    level TEXT NOT NULL,
    error_code TEXT,
    message TEXT NOT NULL,
    dataset_id INTEGER
);
CREATE INDEX IF NOT EXISTS ix_log_machine_ts ON log_events(machine_id, timestamp);
CREATE TABLE IF NOT EXISTS maintenance_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL,
    date TEXT NOT NULL,
    component TEXT NOT NULL,
    action TEXT NOT NULL,            -- normalised action category, e.g. lubrication
    notes TEXT,
    source TEXT NOT NULL DEFAULT 'log',  -- log | feedback
    dataset_id INTEGER
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    doc_type TEXT NOT NULL,
    pages INTEGER NOT NULL DEFAULT 0,
    chunks INTEGER NOT NULL DEFAULT 0,
    mentioned_causes TEXT NOT NULL DEFAULT '[]',
    is_sample INTEGER NOT NULL DEFAULT 0,
    uploaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS anomaly_results (
    machine_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    score REAL NOT NULL,
    is_anomaly INTEGER NOT NULL,
    contributions TEXT NOT NULL,
    PRIMARY KEY (machine_id, timestamp)
);
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL,
    title TEXT NOT NULL,
    start_ts TEXT NOT NULL,
    end_ts TEXT NOT NULL,
    severity TEXT NOT NULL,          -- low | medium | high
    status TEXT NOT NULL,            -- open | investigated | confirmed | rejected
    anomaly_count INTEGER NOT NULL DEFAULT 0,
    peak_score REAL NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'detected',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS investigations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER NOT NULL,
    machine_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,            -- awaiting_review | reviewed
    top_cause TEXT,
    top_posterior REAL,
    steps TEXT NOT NULL,
    report TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL,
    evidence_key TEXT NOT NULL,
    value TEXT NOT NULL,             -- true | false | missing
    source TEXT NOT NULL,
    detail TEXT,
    review_status TEXT NOT NULL DEFAULT 'unreviewed',
    linked_cause TEXT
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL,
    incident_id INTEGER NOT NULL,
    suggested_cause TEXT NOT NULL,
    verdict TEXT NOT NULL,           -- confirmed | rejected
    actual_cause TEXT,
    notes TEXT,
    action_taken TEXT,
    reviewer TEXT,
    update_priors INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bayes_priors (
    cause TEXT PRIMARY KEY,
    pseudo_count REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS prior_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cause TEXT NOT NULL,
    old_prior REAL NOT NULL,
    new_prior REAL NOT NULL,
    reason TEXT NOT NULL,
    feedback_id INTEGER,
    created_at TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _db_path() -> Path:
    return get_settings().db_path


def connect(path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or _db_path(), check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def rows(sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def one(sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    with get_conn() as conn:
        r = conn.execute(sql, params).fetchone()
        return dict(r) if r else None


def execute(sql: str, params: tuple | list = ()) -> int:
    """Run a write statement and return lastrowid."""
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        return cur.lastrowid or 0


def dumps(obj: Any) -> str:
    return json.dumps(obj, default=str)
