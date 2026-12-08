"""Seed a demo state through the running API: reload sample data, investigate every
detected incident and record a few SCRIPTED demo reviews (notes say so).

Run (API must be running):  python -m scripts.demo_seed --api http://localhost:8000
"""
import argparse
import json
import urllib.request


def call(base: str, path: str, data=None):
    req = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"}, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    base = ap.parse_args().api.rstrip("/") + "/api"
    print("reload:", call(base, "/datasets/reset-sample", {})["summary"])
    by_cause = {}
    for inc in sorted(call(base, "/incidents"), key=lambda i: i["id"]):
        r = call(base, "/investigations", {"incident_id": inc["id"]})
        top = r["report"]["top_causes"][0]
        by_cause.setdefault(top["cause"], r["investigation_id"])
        print(f"incident #{inc['id']} {inc['machine_id']} -> {top['label']} ({top['posterior']:.4f})")
    demo = [("cooling_failure", "confirmed", "Coolant strainer found clogged", "Cleaned coolant strainer and flushed heat exchanger"),
            ("valve_malfunction", "confirmed", "Positioner hunting after actuator refit", "Recalibrated valve positioner"),
            ("bearing_wear", "confirmed", "Outer race spalling found", "Replaced bearing assembly")]
    for cause, verdict, notes, action in demo:
        if cause in by_cause:
            call(base, "/feedback", {"investigation_id": by_cause[cause], "verdict": verdict, "notes": notes + " (demo review, scripted)",
                                     "action_taken": action, "reviewer": "demo"})
    # the low-severity noise episode on C-201: an engineer rejects the weak suggestion
    for inv in call(base, "/investigations"):
        if inv["machine_id"] == "C-201" and inv["severity"] == "low":
            call(base, "/feedback", {"investigation_id": inv["id"], "verdict": "rejected", "reviewer": "demo",
                                     "notes": "Short pressure wobble, nothing found on inspection (demo review, scripted)"})
            break
    print("demo reviews recorded")


if __name__ == "__main__":
    main()
