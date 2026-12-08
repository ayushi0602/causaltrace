"""Collect all evidence for an incident window: sensor symptoms, error codes, maintenance history.

Every item is {value: True | False | None, source, detail}. None = missing; it is
reported as missing and left out of the Bayesian update.
"""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

from causaltrace import db
from causaltrace.anomaly.evidence import sensor_evidence
from causaltrace.anomaly.preprocess import load_sensor_frame
from causaltrace.knowledge import ERROR_CODES, categorize_maintenance

CODE_WINDOW_BEFORE = timedelta(hours=2)
CODE_WINDOW_AFTER = timedelta(hours=1)
LOG_COVERAGE_MARGIN = timedelta(hours=24)
THRESHOLDS_DAYS = {"lubrication_overdue": 35, "cooling_service_overdue": 75, "recent_valve_seal_work": 14, "bearing_age_high": 365}


def code_evidence(logs: pd.DataFrame, start: str, end: str) -> tuple[dict[str, dict], list[dict]]:
    """logs: DataFrame with timestamp, error_code, level, message (all logs for the machine)."""
    st, en = pd.Timestamp(start), pd.Timestamp(end)
    if len(logs):
        logs = logs.assign(timestamp=pd.to_datetime(logs["timestamp"]))
    covered = len(logs) and ((logs["timestamp"] >= st - LOG_COVERAGE_MARGIN) & (logs["timestamp"] <= en + LOG_COVERAGE_MARGIN)).any()
    if not covered:
        return ({f"code_{c}": {"value": None, "source": "logs", "detail": "No operational logs cover this period: missing."}
                 for c in ERROR_CODES}, [])
    win = logs[(logs["timestamp"] >= st - CODE_WINDOW_BEFORE) & (logs["timestamp"] <= en + CODE_WINDOW_AFTER)]
    present = win["error_code"].dropna().value_counts().to_dict()
    out = {}
    for c, info in ERROR_CODES.items():
        n = int(present.get(c, 0))
        out[f"code_{c}"] = {"value": n > 0, "source": "logs",
                            "detail": f"{c} ({info['description']}) logged {n}x in window" if n else f"{c} not logged in window"}
    events = win.sort_values("timestamp").assign(timestamp=lambda d: d["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S"))
    return out, events[["timestamp", "level", "error_code", "message"]].where(events.notna(), None).to_dict("records")


def maintenance_evidence(maint: pd.DataFrame, start: str) -> tuple[dict[str, dict], list[dict]]:
    """maint: DataFrame with date, component, action (all maintenance for the machine)."""
    day = pd.Timestamp(start).normalize()
    if not len(maint):
        return ({k: {"value": None, "source": "maintenance", "detail": "No maintenance records for this machine: missing."}
                 for k in THRESHOLDS_DAYS}, [])
    m = maint.assign(date=pd.to_datetime(maint["date"]))
    m = m[m["date"] < day].copy()
    m["category"] = m["action"].map(categorize_maintenance)

    def days_since(cat: str) -> int | None:
        d = m[m["category"] == cat]["date"]
        return None if d.empty else int((day - d.max()).days)

    out = {}
    for key, cat in (("lubrication_overdue", "lubrication"), ("cooling_service_overdue", "cooling_service"),
                     ("bearing_age_high", "bearing_replacement")):
        d = days_since(cat)
        thr = THRESHOLDS_DAYS[key]
        if d is None:
            out[key] = {"value": None, "source": "maintenance", "detail": f"No {cat.replace('_', ' ')} record found: missing."}
        else:
            out[key] = {"value": d > thr, "source": "maintenance",
                        "detail": f"Last {cat.replace('_', ' ')} {d} days before incident (threshold {thr})"}
    recent = [x for x in (days_since("valve_work"), days_since("seal_work")) if x is not None]
    near = min(recent) if recent else None
    out["recent_valve_seal_work"] = {
        "value": near is not None and near <= THRESHOLDS_DAYS["recent_valve_seal_work"], "source": "maintenance",
        "detail": (f"Valve/seal work {near} days before incident" if near is not None else "No valve or seal work on record")
        + f" (threshold {THRESHOLDS_DAYS['recent_valve_seal_work']} days)",
    }
    recent_rows = m.sort_values("date", ascending=False).head(8)
    history = [{"date": r.date.strftime("%Y-%m-%d"), "component": r.component, "action": r.action, "category": r.category}
               for r in recent_rows.itertuples()]
    return out, history


def collect_evidence(machine_id: str, start: str, end: str) -> dict:
    """Database-backed evidence collection used by the workflow."""
    history = load_sensor_frame(machine_id)
    sensors = sensor_evidence(history, start, end) if len(history) else {}
    for k, v in sensors.items():
        v["source"] = "sensors"
    logs = pd.DataFrame(db.rows("SELECT timestamp, level, error_code, message FROM log_events WHERE machine_id=?", (machine_id,)),
                        columns=["timestamp", "level", "error_code", "message"])
    codes, events = code_evidence(logs, start, end)
    maint = pd.DataFrame(db.rows("SELECT date, component, action FROM maintenance_events WHERE machine_id=?", (machine_id,)),
                         columns=["date", "component", "action"])
    mev, mhist = maintenance_evidence(maint, start)
    return {"items": {**sensors, **codes, **mev}, "log_events": events, "maintenance_history": mhist}
