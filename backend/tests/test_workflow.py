import json

import pytest

from causaltrace import db
from causaltrace.workflow.pipeline import STEP_NAMES, WorkflowError, create_manual_incident, run_investigation
from causaltrace.workflow.report import report_to_markdown

SCENARIO_CAUSE = {"S1": "cooling_failure", "S2": "bearing_wear", "S3": "valve_malfunction", "S4": "lubrication_deficiency",
                  "S5": "seal_leakage", "S6": "sensor_fault", "S7": "motor_overload"}


def _incident_for(sc):
    from datetime import datetime, timedelta
    st = datetime.fromisoformat(sc["start"])
    en = st + timedelta(hours=sc["hours"])
    return db.one("SELECT * FROM incidents WHERE machine_id=? AND start_ts<=? AND end_ts>=? ORDER BY anomaly_count DESC",
                  (sc["machine_id"], str(en), str(st)))


def test_every_scenario_produces_an_incident(loaded_db, sample_dir):
    scenarios = json.loads((sample_dir / "scenario_labels.json").read_text())["scenarios"]
    for sc in scenarios:
        assert _incident_for(sc) is not None, sc["id"]


def test_full_workflow_runs_all_nine_steps(loaded_db, sample_dir):
    sc = json.loads((sample_dir / "scenario_labels.json").read_text())["scenarios"][0]  # S1 cooling failure
    inc = _incident_for(sc)
    res = run_investigation(inc["id"])
    assert [s["name"] for s in res["steps"]] == list(STEP_NAMES.values())
    assert all(s["status"] == "completed" for s in res["steps"][:-1])
    assert res["steps"][-1]["status"] == "awaiting_review"
    rep = res["report"]
    assert rep["top_causes"][0]["cause"] == "cooling_failure"
    assert rep["top_causes"][0]["status"].startswith("Unconfirmed")
    assert rep["document_evidence"] and rep["recommended_actions"]
    assert "Cooling system" in rep["affected_components"]
    assert "no LLM" in rep["mode"]
    inv = db.one("SELECT * FROM investigations WHERE id=?", (res["investigation_id"],))
    assert inv["status"] == "awaiting_review" and len(json.loads(inv["steps"])) == 9
    assert db.one("SELECT status FROM incidents WHERE id=?", (inc["id"],))["status"] == "investigated"
    ev = db.rows("SELECT * FROM evidence_records WHERE investigation_id=?", (res["investigation_id"],))
    assert {e["value"] for e in ev} <= {"true", "false", "missing"} and len(ev) == 19
    md = report_to_markdown(rep, res["investigation_id"])
    assert "Ranked root causes" in md and "Missing information" in md


@pytest.mark.parametrize("sid", list(SCENARIO_CAUSE))
def test_scenario_top_cause(loaded_db, sample_dir, sid):
    sc = {s["id"]: s for s in json.loads((sample_dir / "scenario_labels.json").read_text())["scenarios"]}[sid]
    res = run_investigation(_incident_for(sc)["id"])
    ranking = [c["cause"] for c in res["report"]["posteriors"]]
    assert SCENARIO_CAUSE[sid] in ranking[:3]


def test_manual_incident_validation(loaded_db):
    with pytest.raises(ValueError):
        create_manual_incident("P-101", "2026-11-10 00:00", "2026-11-09 00:00")
    with pytest.raises(ValueError):
        create_manual_incident("NOPE-1", "2026-11-10 00:00", "2026-11-10 05:00")
    iid = create_manual_incident("P-101", "2026-11-12 00:00", "2026-11-12 06:00")
    res = run_investigation(iid)  # a quiet period should still produce an honest, low-evidence report
    rep = res["report"]
    assert rep["anomalies"]["symptoms_observed"] == []
    assert rep["uncertainty"]["confidence"].startswith("insufficient evidence")
    assert rep["top_causes"][0]["status"].startswith("Not suggested")


def test_workflow_failure_is_structured(loaded_db):
    with pytest.raises(WorkflowError) as exc:
        run_investigation(999999)
    assert exc.value.steps[-1]["status"] == "failed"
