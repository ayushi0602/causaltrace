import pytest

from causaltrace import db
from causaltrace.bayesian.evidence import code_evidence, maintenance_evidence
from causaltrace.bayesian.model import rank_causes
from causaltrace.bayesian.priors import apply_feedback_update, current_priors, ensure_priors, reset_priors
from causaltrace.bayesian.spec import CAUSES, LIKELIHOODS, PRIORS
import pandas as pd


def test_spec_is_consistent():
    assert abs(sum(PRIORS.values()) - 1) < 1e-9
    for var, row in LIKELIHOODS.items():
        assert set(row) == set(CAUSES), var
        assert all(0 < p < 1 for p in row.values()), var


def test_no_evidence_returns_priors():
    r = rank_causes({})
    for item in r["ranking"]:
        assert item["posterior"] == pytest.approx(PRIORS[item["cause"]], abs=1e-4)
    assert len(r["missing"]) == len(LIKELIHOODS)


def test_missing_evidence_is_not_used():
    with_none = rank_causes({"high_temperature": True, "high_vibration": None})
    without = rank_causes({"high_temperature": True})
    assert with_none["ranking"] == without["ranking"]
    assert "high_vibration" in with_none["missing"]
    assert "high_vibration" not in with_none["observed"]


def test_update_direction_and_normalisation():
    r = rank_causes({"high_temperature": True, "code_E520": True, "high_vibration": False})
    assert r["top_cause"] == "cooling_failure"
    assert sum(x["posterior"] for x in r["ranking"]) == pytest.approx(1, abs=1e-3)
    post = {x["cause"]: x["posterior"] for x in r["ranking"]}
    assert post["cooling_failure"] > PRIORS["cooling_failure"]
    assert post["bearing_wear"] < PRIORS["bearing_wear"]
    top_inf = r["influences"][0]
    assert top_inf["effect"] == "supports" and top_inf["log10_lr"] > 0


def test_manual_posterior_matches_formula():
    ev = {"pressure_fluctuation": True}
    r = rank_causes(ev)
    num = {c: PRIORS[c] * LIKELIHOODS["pressure_fluctuation"][c] for c in CAUSES}
    z = sum(num.values())
    for item in r["ranking"]:
        assert item["posterior"] == pytest.approx(num[item["cause"]] / z, abs=1e-4)


def test_unknown_variable_rejected():
    with pytest.raises(ValueError):
        rank_causes({"made_up": True})


def test_code_and_maintenance_evidence():
    logs = pd.DataFrame([{"timestamp": "2026-11-08 09:00:00", "level": "ERROR", "error_code": "E520", "message": "x"},
                         {"timestamp": "2026-11-01 09:00:00", "level": "INFO", "error_code": None, "message": "ok"}])
    ev, events = code_evidence(logs, "2026-11-08 06:00:00", "2026-11-08 16:00:00")
    assert ev["code_E520"]["value"] is True and ev["code_E205"]["value"] is False and len(events) == 1
    ev2, _ = code_evidence(logs.iloc[0:0], "2026-11-08 06:00:00", "2026-11-08 16:00:00")
    assert all(v["value"] is None for v in ev2.values())  # no logs at all -> missing, not "absent"
    maint = pd.DataFrame([{"date": "2026-08-04", "component": "Cooling system", "action": "Cooling service: cleaned coolant filter"},
                          {"date": "2026-10-25", "component": "Lubrication system", "action": "Greased bearings"}])
    mev, hist = maintenance_evidence(maint, "2026-11-08 06:00:00")
    assert mev["cooling_service_overdue"]["value"] is True
    assert mev["lubrication_overdue"]["value"] is False
    assert mev["bearing_age_high"]["value"] is None  # no record -> missing
    assert len(hist) == 2


def test_prior_update_is_recorded(loaded_db):
    reset_priors()
    before = current_priors()
    n_hist = len(db.rows("SELECT id FROM prior_history"))
    changes = apply_feedback_update("seal_leakage", feedback_id=999, reason="test: confirmed seal leakage")
    after = current_priors()
    assert after["seal_leakage"] > before["seal_leakage"]
    assert sum(after.values()) == pytest.approx(1)
    assert len(changes) == len(CAUSES)  # renormalisation changes every prior; each change is logged
    rows = db.rows("SELECT * FROM prior_history WHERE feedback_id=999")
    assert len(rows) == len(CAUSES) and all(r["reason"] == "test: confirmed seal leakage" for r in rows)
    assert len(db.rows("SELECT id FROM prior_history")) == n_hist + len(CAUSES)
    reset_priors()


def test_no_abnormal_evidence_suggests_nothing():
    r = rank_causes({"high_temperature": False, "high_vibration": False, "code_E101": False, "lubrication_overdue": True})
    assert r["has_abnormal_evidence"] is False and r["confidence"].startswith("insufficient evidence")
