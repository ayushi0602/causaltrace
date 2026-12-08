import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(loaded_db):
    from causaltrace.api.main import app
    with TestClient(app) as c:
        yield c


def test_health_and_meta(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["graph_backend"] == "networkx" and h["indexed_chunks"] > 0
    m = client.get("/api/meta").json()
    assert len(m["causes"]) == 9 and len(m["evidence_variables"]) == 19


def test_machines_and_sensors(client):
    ms = client.get("/api/machines").json()
    assert {m["machine_id"] for m in ms} >= {"P-101", "P-102", "C-201", "M-301", "H-401"}
    d = client.get("/api/machines/P-101").json()
    assert d["components"] and d["stats"]["readings"] == 4320
    s = client.get("/api/machines/P-101/sensors", params={"start": "2026-11-08", "end": "2026-11-08"}).json()
    assert s["total_points"] == 144 and any(p["is_anomaly"] for p in s["points"])
    anomalous = [p for p in s["points"] if p["is_anomaly"]]
    assert anomalous[0]["contributions"]
    assert client.get("/api/machines/NOPE/sensors").status_code == 404


def test_structured_errors(client):
    r = client.get("/api/machines/NOPE")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    r = client.post("/api/investigations", json={})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    r = client.post("/api/rca/bayesian", json={"evidence": {"bogus": True}})
    assert r.status_code == 422


def test_upload_validation(client):
    r = client.post("/api/datasets/upload", data={"kind": "sensor"}, files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")})
    assert r.status_code == 422 and "Missing required column" in r.json()["error"]["message"]
    r = client.post("/api/datasets/upload", data={"kind": "weird"}, files={"file": ("x.csv", b"a\n1\n", "text/csv")})
    assert r.status_code == 400
    r = client.post("/api/documents/upload", files={"file": ("x.docx", b"hello", "application/octet-stream")})
    assert r.status_code == 422
    ds = client.get("/api/datasets").json()
    assert any(d["status"] == "failed" for d in ds) and any(d["is_sample"] for d in ds)


def test_document_upload_and_search(client):
    r = client.post("/api/documents/upload", files={"file": ("note.txt", b"Gearbox oil level low leads to insufficient lubrication and overheating.", "text/plain")})
    assert r.status_code == 200 and "lubrication_deficiency" in r.json()["mentioned_causes"]
    hits = client.get("/api/rag/search", params={"q": "gearbox oil low", "k": 3}).json()["passages"]
    assert hits[0]["document"] == "note.txt"


def test_investigation_report_feedback_flow(client):
    inc = client.post("/api/incidents", json={"machine_id": "C-201", "start": "2026-11-13T09:00:00", "end": "2026-11-13T23:00:00"}).json()
    res = client.post("/api/investigations", json={"incident_id": inc["id"]}).json()
    assert len(res["steps"]) == 9
    inv_id = res["investigation_id"]
    rep = client.get(f"/api/reports/{inv_id}").json()
    assert rep["top_causes"][0]["cause"] == "bearing_wear"
    md = client.get(f"/api/reports/{inv_id}/markdown").text
    assert md.startswith("# Diagnostic report")
    fb = client.post("/api/feedback", json={"investigation_id": inv_id, "verdict": "confirmed", "action_taken": "Replaced bearing"})
    assert fb.status_code == 200 and fb.json()["priors_updated"]
    assert client.post("/api/feedback", json={"investigation_id": inv_id, "verdict": "confirmed"}).status_code == 409
    assert client.get("/api/priors/history").json()[0]["feedback_id"] == fb.json()["feedback"]["id"]
    hist = client.get("/api/history", params={"machine_id": "C-201"}).json()
    assert any(h["diagnosis"] == "confirmed" for h in hist)
    g = client.get("/api/graph", params={"machine_id": "C-201"}).json()
    assert any(n["label"] == "Incident" for n in g["nodes"])  # reviewed incident added to the graph


def test_bayesian_graph_and_dashboard_endpoints(client):
    r = client.post("/api/rca/bayesian", json={"evidence": {"pressure_drop": True, "code_E330": True, "high_vibration": None}}).json()
    assert r["top_cause"] == "seal_leakage" and "high_vibration" in r["missing"]
    model = client.get("/api/rca/model").json()
    assert "Illustrative" in model["disclaimer"]
    c = client.get("/api/graph/causes", params={"symptoms": "high_vibration", "codes": "E205"}).json()
    assert "bearing_wear" in [x["cause"] for x in c]
    assert client.get("/api/graph/node/cause:bearing_wear").json()["node"]["label"] == "RootCause"
    d = client.get("/api/analytics/dashboard").json()
    assert d["totals"]["investigations"] >= 1
    assert client.get("/api/history", params={"date_from": "garbage"}).status_code == 422


def test_anomaly_run_endpoint(client):
    r = client.post("/api/anomalies/run", json={"machine_id": "H-401"}).json()
    assert r["results"][0]["anomalies"] > 0
    eps = client.get("/api/anomalies/episodes", params={"machine_id": "H-401"}).json()
    assert any(e["start"] <= "2026-11-24 19:00:00" and e["end"] >= "2026-11-24 10:00:00" for e in eps)
