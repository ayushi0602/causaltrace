"""Structured diagnostic report (extractive / rule-based; no LLM).

The report keeps three kinds of content apart:
  * MEASURED / RETRIEVED evidence (sensor statistics, log lines, verbatim passages)
  * MODEL OUTPUT (posteriors from the Bayesian model)
  * GENERATED text (templated sentences and recommended actions)
No cause is ever marked confirmed here: confirmation only comes from human review.
"""
from __future__ import annotations

import re

from causaltrace import db
from causaltrace.bayesian.spec import VARIABLES
from causaltrace.knowledge import MAINTENANCE_ACTIONS, ROOT_CAUSES, SYMPTOMS, cause_label

MODE = "Extractive / rule-based explanation mode (no LLM configured)"
DISCLAIMER = ("Probabilities come from a hand-specified Bayesian model with illustrative numbers. They are not "
              "validated industrial failure probabilities. All causes are hypotheses until confirmed by an engineer.")


def _sentences_mentioning(text: str, keywords: list[str], limit: int = 2) -> list[str]:
    sents = re.split(r"(?<=[.!?])\s+", text.replace("\n", " "))
    hits = [s.strip() for s in sents if any(k in s.lower() for k in keywords)]
    return hits[:limit]


def _desc(var: str, items: dict) -> str:
    """Describe an observation, making clear when it is the ABSENCE of something that matters."""
    observed = items.get(var, {}).get("value")
    return VARIABLES[var][1] if observed else f"NOT: {VARIABLES[var][1]}"


def fmt_p(p: float) -> str:
    """Never print a model probability as exactly 0 or 1."""
    if p < 0.0005:  # the model never yields exactly 0 (all likelihoods > 0); stored values are rounded
        return "<0.001"
    if 0.9995 <= p < 1:
        return ">0.999"
    return f"{p:.3f}"


def build_report(state: dict) -> dict:
    inc, machine = state["incident"], state["machine"]
    items = state["evidence"]["items"]
    bayes = state["bayes"]
    passages = state["documents"]["passages"]
    graph_c = {c["cause"]: c for c in state["graph_candidates"]}
    top3 = bayes["ranking"][:3]
    observed_true = [k for k, v in items.items() if v["value"] is True]
    symptoms = [k for k in observed_true if k in SYMPTOMS]
    codes = [k.replace("code_", "") for k in observed_true if k.startswith("code_")]

    top_causes = []
    for r in top3:
        c = r["cause"]
        docs = [p for p in passages if c in p.get("causes", [])]
        top_causes.append({
            "cause": c, "label": r["label"], "posterior": r["posterior"], "prior": r["prior"],
            "status": "Unconfirmed: requires human review",
            "supporting_observations": [{"variable": v, "description": _desc(v, items), "detail": items.get(v, {}).get("detail")}
                                        for v in r["supporting"]],
            "observations_against": [{"variable": v, "description": _desc(v, items), "detail": items.get(v, {}).get("detail")}
                                     for v in r["against"]],
            "graph_paths": graph_c.get(c, {}).get("paths", []),
            "in_graph_candidates": c in graph_c,
            "supporting_documents": sorted({p["document"] for p in docs}),
            "component": ROOT_CAUSES.get(c, {}).get("component"),
        })

    top = top3[0]
    if not bayes.get("has_abnormal_evidence", True):
        for tc in top_causes:
            tc["status"] = "Not suggested: no abnormal evidence in this window"
    act_causes = [top["cause"]] + ([top3[1]["cause"]] if top["posterior"] < 0.7 else [])
    actions = []
    for c in act_causes:
        for a in ROOT_CAUSES.get(c, {}).get("actions", []):
            actions.append({"action": MAINTENANCE_ACTIONS[a], "for_cause": cause_label(c), "priority": "first" if c == top["cause"] else "if first check is negative"})
    if not bayes.get("has_abnormal_evidence", True):
        actions = [{"action": "No corrective action suggested: no abnormal sensor symptom or error code in this window. "
                              "Widen the window or check data coverage if a problem was reported.",
                    "for_cause": "n/a", "priority": "first"}]
    elif top["cause"] == "other" or not actions:
        actions.append({"action": "Escalate to a reliability engineer: the evidence does not match a modelled cause",
                        "for_cause": "Other / unmodelled cause", "priority": "first"})

    affected = []
    for tc in top_causes[:2]:
        if tc is not top_causes[0] and tc["posterior"] < 0.10:
            continue  # only causes with non-negligible probability point at a component
        comp = tc["component"]
        if comp and comp in [c["component"] for c in state["components"]] and comp not in affected:
            affected.append(comp)

    missing = [{"variable": k, "description": VARIABLES[k][1], "detail": v["detail"]}
               for k, v in items.items() if v["value"] is None]
    missing_notes = []
    if not passages:
        missing_notes.append("No documents were retrieved (document index empty).")
    if any(m["variable"].startswith("code_") for m in missing):
        missing_notes.append("Error-code evidence missing: no logs cover this period.")

    # ---- generated (templated) explanation, quoting retrieved text verbatim
    kw = ROOT_CAUSES.get(top["cause"], {}).get("keywords", [])
    quotes = []
    for p in passages:
        for s in _sentences_mentioning(p["text"], kw, 1):
            quotes.append({"document": p["document"], "sentence": s})
        if len(quotes) >= 2:
            break
    sym_txt = ", ".join(SYMPTOMS[s].lower() for s in symptoms) or "no clear sensor symptom"
    code_txt = ", ".join(codes) or "no error codes"
    explanation = (
        f"Between {inc['start_ts']} and {inc['end_ts']}, {machine['machine_id']} ({machine['name']}) showed {sym_txt}; "
        f"logs contained {code_txt}. The Bayesian model ranks '{top['label']}' highest "
        f"(posterior {fmt_p(top['posterior'])}, prior {top['prior']:.2f}; {bayes['confidence']}). "
    )
    if bayes["influences"]:
        inf = bayes["influences"][0]
        explanation += (f"The most influential observation was '{inf['description']}' "
                        f"({'present' if inf['observed'] else 'absent'}; likelihood ratio 10^{inf['log10_lr']:+.2f}). ")
    if len(top3) > 1:
        explanation += f"Runner-up: '{top3[1]['label']}' ({fmt_p(top3[1]['posterior'])})."

    window = state["anomalies"]
    return {
        "mode": MODE,
        "disclaimer": DISCLAIMER,
        "incident_summary": {
            "incident_id": inc["id"], "title": inc["title"], "machine_id": machine["machine_id"], "machine_name": machine["name"],
            "machine_type": machine["machine_type"], "location": machine.get("location"), "window_start": inc["start_ts"],
            "window_end": inc["end_ts"], "severity": inc["severity"],
        },
        "anomalies": {"count": window["anomaly_count"], "readings": window["readings"], "peak_score": window["peak_score"],
                      "top_parameters": window["top_parameters"], "symptoms_observed": [SYMPTOMS[s] for s in symptoms]},
        "affected_components": affected,
        "top_causes": top_causes,
        "posteriors": [{"cause": r["cause"], "label": r["label"], "prior": r["prior"], "posterior": r["posterior"]} for r in bayes["ranking"]],
        "supporting_sensor_observations": [{"symptom": SYMPTOMS[k], "detail": items[k]["detail"]} for k in symptoms],
        "relevant_logs": [e for e in state["evidence"]["log_events"] if e.get("error_code")][:15],
        "maintenance_history": state["evidence"]["maintenance_history"],
        "document_evidence": [{"document": p["document"], "doc_type": p["doc_type"], "score": p["score"], "passage": p["text"],
                               "supports": p["supports_labels"]} for p in passages],
        "recommended_actions": actions,
        "explanation": {"text": explanation, "quoted_evidence": quotes, "generated_by": MODE},
        "missing_information": missing, "missing_notes": missing_notes,
        "uncertainty": {"confidence": bayes["confidence"], "top_posterior": bayes["top_posterior"], "margin": bayes["margin"],
                        "assumptions": bayes["assumptions"]},
        "review_status": "awaiting_review",
    }


def report_to_markdown(report: dict, investigation_id: int | None = None, created_at: str | None = None) -> str:
    s = report["incident_summary"]
    L = [f"# Diagnostic report: incident #{s['incident_id']}", ""]
    if investigation_id:
        L.append(f"Investigation #{investigation_id} · generated {created_at or db.now_iso()} · {report['mode']}")
    L += ["", f"> {report['disclaimer']}", "", "## Incident summary",
          f"- **Machine:** {s['machine_id']} {s['machine_name']} ({s['machine_type']}, {s['location']})",
          f"- **Window:** {s['window_start']} → {s['window_end']} · severity **{s['severity']}**",
          f"- **Anomalies:** {report['anomalies']['count']} of {report['anomalies']['readings']} readings; "
          f"top parameters: {', '.join(report['anomalies']['top_parameters']) or 'n/a'}",
          f"- **Symptoms observed:** {', '.join(report['anomalies']['symptoms_observed']) or 'none'}",
          f"- **Affected components (hypothesised):** {', '.join(report['affected_components']) or 'n/a'}",
          "", "## Ranked root causes (model output, unconfirmed)", "", "| # | Cause | Prior | Posterior |", "|---|---|---|---|"]
    for i, p in enumerate(report["posteriors"][:5], 1):
        L.append(f"| {i} | {p['label']} | {p['prior']:.3f} | {fmt_p(p['posterior'])} |")
    for tc in report["top_causes"]:
        L += ["", f"### {tc['label']} (posterior {fmt_p(tc['posterior'])}): {tc['status']}"]
        for o in tc["supporting_observations"]:
            L.append(f"- supports: {o['description']}: {o['detail']}")
        for o in tc["observations_against"]:
            L.append(f"- against: {o['description']}: {o['detail']}")
        for p in tc["graph_paths"][:3]:
            L.append(f"- graph path: {p}")
    L += ["", "## Relevant logs (verbatim)"] + [f"- `{e['timestamp']}` {e['level']} {e['error_code']}: {e['message']}" for e in report["relevant_logs"]]
    L += ["", "## Retrieved document evidence (verbatim passages)"]
    for d in report["document_evidence"]:
        L.append(f"- **{d['document']}** (relevance {d['score']:.2f}; mentions: {', '.join(d['supports']) or 'none'}): "
                 f"\"{d['passage'][:300]}{'…' if len(d['passage']) > 300 else ''}\"")
    L += ["", "## Recommended inspection / maintenance actions (rule-based, generated)"]
    L += [f"- {a['action']} ({a['for_cause']}; {a['priority']})" for a in report["recommended_actions"]]
    L += ["", "## Explanation (generated from templates)", report["explanation"]["text"]]
    L += ["", "## Missing information"] + ([f"- {m['description']}: {m['detail']}" for m in report["missing_information"]] or ["- none"])
    L += [f"- {n}" for n in report["missing_notes"]]
    u = report["uncertainty"]
    L += ["", "## Uncertainty", f"- Confidence: {u['confidence']} (top posterior {fmt_p(u['top_posterior'])}, margin {fmt_p(u['margin'])})"]
    L += [f"- Assumption: {a}" for a in u["assumptions"]]
    return "\n".join(L) + "\n"
