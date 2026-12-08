"""Dashboard analytics and incident history (plain SQL)."""
from __future__ import annotations

from causaltrace import db
from causaltrace.knowledge import cause_label


def dashboard() -> dict:
    totals = db.one(
        "SELECT (SELECT COUNT(*) FROM machines) AS machines, (SELECT COUNT(*) FROM sensor_readings) AS readings,"
        " (SELECT COUNT(*) FROM anomaly_results WHERE is_anomaly=1) AS anomalies, (SELECT COUNT(*) FROM incidents) AS incidents,"
        " (SELECT COUNT(*) FROM investigations) AS investigations, (SELECT COUNT(*) FROM feedback) AS reviews,"
        " (SELECT COUNT(*) FROM documents) AS documents, (SELECT COUNT(*) FROM log_events WHERE error_code IS NOT NULL) AS error_events"
    )
    status = {r["status"]: r["n"] for r in db.rows("SELECT status, COUNT(*) AS n FROM incidents GROUP BY status")}
    severity = {r["severity"]: r["n"] for r in db.rows("SELECT severity, COUNT(*) AS n FROM incidents GROUP BY severity")}
    per_day = db.rows("SELECT substr(timestamp,1,10) AS day, machine_id, SUM(is_anomaly) AS n FROM anomaly_results GROUP BY day, machine_id ORDER BY day")
    days: dict[str, dict] = {}
    for r in per_day:
        days.setdefault(r["day"], {"day": r["day"]})[r["machine_id"]] = r["n"]
    suggested = [{"cause": r["top_cause"], "label": cause_label(r["top_cause"]), "count": r["n"]}
                 for r in db.rows("SELECT top_cause, COUNT(*) AS n FROM investigations GROUP BY top_cause ORDER BY n DESC")]
    confirmed = [{"cause": r["actual_cause"], "label": cause_label(r["actual_cause"]), "count": r["n"]}
                 for r in db.rows("SELECT actual_cause, COUNT(*) AS n FROM feedback WHERE actual_cause IS NOT NULL GROUP BY actual_cause ORDER BY n DESC")]
    outcomes = {r["verdict"]: r["n"] for r in db.rows("SELECT verdict, COUNT(*) AS n FROM feedback GROUP BY verdict")}
    awaiting = db.one("SELECT COUNT(*) AS n FROM investigations WHERE status='awaiting_review'")["n"]
    machines = db.rows(
        "SELECT m.machine_id, m.name, m.machine_type, m.location,"
        " (SELECT COUNT(*) FROM incidents i WHERE i.machine_id=m.machine_id AND i.status IN ('open','investigated')) AS open_incidents,"
        " (SELECT COUNT(*) FROM anomaly_results a WHERE a.machine_id=m.machine_id AND a.is_anomaly=1) AS anomalies,"
        " (SELECT MAX(timestamp) FROM sensor_readings s WHERE s.machine_id=m.machine_id) AS last_reading"
        " FROM machines m ORDER BY m.machine_id"
    )
    recent_incidents = db.rows("SELECT * FROM incidents ORDER BY start_ts DESC LIMIT 6")
    recent_maint = db.rows("SELECT * FROM maintenance_events ORDER BY date DESC, id DESC LIMIT 8")
    return {"totals": totals, "incident_status": status, "incident_severity": severity, "anomalies_per_day": list(days.values()),
            "suggested_causes": suggested, "confirmed_causes": confirmed,
            "review_outcomes": {"confirmed": outcomes.get("confirmed", 0), "rejected": outcomes.get("rejected", 0), "awaiting_review": awaiting},
            "machines": machines, "recent_incidents": recent_incidents, "recent_maintenance": recent_maint}


def incident_history(machine_id: str | None = None, date_from: str | None = None, date_to: str | None = None,
                     severity: str | None = None, status: str | None = None) -> list[dict]:
    sql = ("SELECT i.*, inv.id AS investigation_id, inv.top_cause, inv.top_posterior, inv.status AS investigation_status,"
           " f.verdict, f.actual_cause, f.action_taken, f.notes, f.reviewer"
           " FROM incidents i"
           " LEFT JOIN investigations inv ON inv.id = (SELECT MAX(id) FROM investigations WHERE incident_id = i.id)"
           # feedback is looked up per incident, so re-investigating a reviewed incident keeps its outcome
           " LEFT JOIN feedback f ON f.id = (SELECT MAX(id) FROM feedback WHERE incident_id = i.id) WHERE 1=1")
    params: list = []
    if machine_id:
        sql += " AND i.machine_id = ?"
        params.append(machine_id)
    if date_from:
        sql += " AND i.end_ts >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND i.start_ts <= ?"
        params.append(date_to + " 23:59:59" if len(date_to) == 10 else date_to)
    if severity:
        sql += " AND i.severity = ?"
        params.append(severity)
    if status:
        sql += " AND i.status = ?"
        params.append(status)
    out = db.rows(sql + " ORDER BY i.start_ts DESC", params)
    for r in out:
        r["top_cause_label"] = cause_label(r["top_cause"]) if r["top_cause"] else None
        r["actual_cause_label"] = cause_label(r["actual_cause"]) if r["actual_cause"] else None
        r["diagnosis"] = ("confirmed" if r["verdict"] == "confirmed" else "corrected" if r["actual_cause"]
                          else "rejected" if r["verdict"] == "rejected" else "unconfirmed" if r["investigation_id"] else "not investigated")
    return out
