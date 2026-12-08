import pytest

from causaltrace import db
from causaltrace.bayesian.priors import current_priors, reset_priors
from causaltrace.feedback.analytics import dashboard, incident_history
from causaltrace.feedback.service import FeedbackError, submit_feedback
from causaltrace.workflow.pipeline import create_manual_incident, run_investigation


def _new_investigation(machine="H-401", start="2026-11-24 10:00", end="2026-11-24 19:00"):
    return run_investigation(create_manual_incident(machine, start, end))


def test_confirm_feedback_stores_everything(loaded_db):
    reset_priors()
    res = _new_investigation()
    inv_id, suggested = res["investigation_id"], res["report"]["top_causes"][0]["cause"]
    before = current_priors()
    out = submit_feedback(inv_id, "confirmed", notes="Rod seal worn", action_taken="Replaced rod seal", reviewer="T. Engineer")
    fb = db.one("SELECT * FROM feedback WHERE id=?", (out["feedback"]["id"],))
    assert fb["verdict"] == "confirmed" and fb["actual_cause"] == suggested and fb["notes"] == "Rod seal worn"
    assert db.one("SELECT status FROM investigations WHERE id=?", (inv_id,))["status"] == "reviewed"
    assert db.one("SELECT status FROM incidents WHERE id=?", (fb["incident_id"],))["status"] == "confirmed"
    ev = db.rows("SELECT review_status, linked_cause FROM evidence_records WHERE investigation_id=?", (inv_id,))
    assert ev and all(e["review_status"] == "reviewed" and e["linked_cause"] == suggested for e in ev)
    m = db.one("SELECT * FROM maintenance_events WHERE source='feedback' AND action='Replaced rod seal'")
    assert m is not None and m["machine_id"] == "H-401"
    after = current_priors()
    assert after[suggested] > before[suggested]
    hist = db.rows("SELECT * FROM prior_history WHERE feedback_id=?", (fb["id"],))
    assert hist and all(f"Feedback #{fb['id']}" in h["reason"] for h in hist)
    assert any(h["cause"] == suggested and h["new_prior"] > h["old_prior"] for h in hist)
    with pytest.raises(FeedbackError) as exc:  # second review of the same investigation
        submit_feedback(inv_id, "confirmed")
    assert exc.value.status_code == 409
    reset_priors()


def test_reject_with_actual_cause_and_without(loaded_db):
    res = _new_investigation()
    inv_id, suggested = res["investigation_id"], res["report"]["top_causes"][0]["cause"]
    other = "valve_malfunction" if suggested != "valve_malfunction" else "seal_leakage"
    with pytest.raises(FeedbackError):
        submit_feedback(inv_id, "rejected", actual_cause=suggested)
    out = submit_feedback(inv_id, "rejected", actual_cause=other, update_priors=False)
    assert out["priors_updated"] is False and out["incident_status"] == "confirmed"
    res2 = _new_investigation()
    n_hist = len(db.rows("SELECT id FROM prior_history"))
    out2 = submit_feedback(res2["investigation_id"], "rejected")
    assert out2["incident_status"] == "rejected" and out2["prior_changes"] == []
    assert len(db.rows("SELECT id FROM prior_history")) == n_hist  # nothing changed -> nothing recorded


def test_feedback_validation(loaded_db):
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(999999, "confirmed")
    assert exc.value.status_code == 404


def test_history_filters_and_dashboard(loaded_db):
    allrows = incident_history()
    assert allrows
    assert all(r["machine_id"] == "P-101" for r in incident_history(machine_id="P-101"))
    assert all(r["severity"] == "high" for r in incident_history(severity="high"))
    assert all(r["start_ts"] <= "2026-11-10 23:59:59" for r in incident_history(date_to="2026-11-10"))
    d = dashboard()
    assert d["totals"]["machines"] >= 5 and d["totals"]["anomalies"] > 0
    assert d["anomalies_per_day"] and d["machines"]
    assert set(d["review_outcomes"]) == {"confirmed", "rejected", "awaiting_review"}


def test_reinvestigating_a_reviewed_incident_keeps_its_outcome(loaded_db):
    res = _new_investigation(machine="P-102", start="2026-11-17 13:00", end="2026-11-17 21:00")
    submit_feedback(res["investigation_id"], "confirmed", update_priors=False)
    run_investigation(res["incident_id"])  # a second, unreviewed investigation of the same incident
    row = next(r for r in incident_history() if r["id"] == res["incident_id"])
    assert row["diagnosis"] == "confirmed" and row["status"] == "confirmed"


def test_reviews_are_added_to_the_knowledge_graph(loaded_db):
    from causaltrace.graph.builder import get_graph, nid

    res = _new_investigation()
    inv_id, suggested = res["investigation_id"], res["report"]["top_causes"][0]["cause"]
    other = "valve_malfunction" if suggested != "valve_malfunction" else "seal_leakage"
    out = submit_feedback(inv_id, "rejected", actual_cause=other, update_priors=False)
    incident = nid("incident", str(out["feedback"]["incident_id"]))
    g = get_graph()
    rels = {(e["rel"], e["target"]) for e in g.out_edges(incident)}
    assert ("CONFIRMED_AS", nid("cause", other)) in rels
    assert ("RULED_OUT", nid("cause", suggested)) in rels
    assert any(e["rel"] == "HAD_INCIDENT" for e in g.in_edges(incident))
