"""Human review: store feedback, update evidence records, maintenance log and priors."""
from __future__ import annotations

import logging

from causaltrace import db
from causaltrace.bayesian.priors import apply_feedback_update
from causaltrace.bayesian.spec import CAUSES
from causaltrace.knowledge import ROOT_CAUSES, cause_label

log = logging.getLogger(__name__)


class FeedbackError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def submit_feedback(investigation_id: int, verdict: str, actual_cause: str | None = None, notes: str = "",
                    action_taken: str = "", reviewer: str = "", update_priors: bool = True) -> dict:
    inv = db.one("SELECT * FROM investigations WHERE id=?", (investigation_id,))
    if not inv:
        raise FeedbackError(f"Investigation {investigation_id} not found", 404)
    if inv["status"] == "reviewed":
        raise FeedbackError(f"Investigation {investigation_id} has already been reviewed", 409)
    if verdict not in ("confirmed", "rejected"):
        raise FeedbackError("verdict must be 'confirmed' or 'rejected'")
    suggested = inv["top_cause"]
    if verdict == "confirmed":
        if actual_cause and actual_cause != suggested:
            raise FeedbackError("When confirming, the actual cause is the suggested cause; use 'rejected' to select a different one")
        actual_cause = suggested
    if actual_cause is not None and actual_cause not in CAUSES:
        raise FeedbackError(f"Unknown cause '{actual_cause}'")
    if verdict == "rejected" and actual_cause == suggested:
        raise FeedbackError("A rejected suggestion cannot also be the actual cause")

    fb_id = db.execute(
        "INSERT INTO feedback (investigation_id, incident_id, suggested_cause, verdict, actual_cause, notes, action_taken, reviewer, update_priors, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (investigation_id, inv["incident_id"], suggested, verdict, actual_cause, notes, action_taken, reviewer,
         int(update_priors), db.now_iso()),
    )
    incident = db.one("SELECT * FROM incidents WHERE id=?", (inv["incident_id"],))
    new_status = "confirmed" if actual_cause else "rejected"
    with db.get_conn() as conn:
        conn.execute("UPDATE investigations SET status='reviewed' WHERE id=?", (investigation_id,))
        conn.execute("UPDATE incidents SET status=? WHERE id=?", (new_status, inv["incident_id"]))
        conn.execute("UPDATE evidence_records SET review_status='reviewed', linked_cause=? WHERE investigation_id=?",
                     (actual_cause, investigation_id))
        if action_taken.strip():
            comp = ROOT_CAUSES.get(actual_cause or "", {}).get("component", "General")
            conn.execute(
                "INSERT INTO maintenance_events (machine_id, date, component, action, notes, source) VALUES (?,?,?,?,?,?)",
                (inv["machine_id"], incident["end_ts"][:10], comp, action_taken.strip(), f"Recorded via feedback #{fb_id}", "feedback"),
            )

    changes = []
    if update_priors and actual_cause:
        reason = (f"Feedback #{fb_id} (investigation #{investigation_id}): engineer {verdict} suggestion "
                  f"'{cause_label(suggested)}'; actual cause '{cause_label(actual_cause)}'")
        changes = apply_feedback_update(actual_cause, fb_id, reason)
    elif not actual_cause:
        log.info("Feedback %s rejected the suggestion without naming a cause: priors unchanged", fb_id)

    from causaltrace.graph.builder import rebuild_graph
    rebuild_graph()
    fb = db.one("SELECT * FROM feedback WHERE id=?", (fb_id,))
    return {"feedback": fb, "prior_changes": changes, "incident_status": new_status,
            "priors_updated": bool(changes),
            "note": None if changes else "Priors not changed (no actual cause given, or prior update disabled)."}
