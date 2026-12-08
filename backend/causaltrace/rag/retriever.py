"""Retrieve document evidence for an incident from its symptoms and error codes.

Retrieved passages are EVIDENCE shown to the engineer. They are kept separate
from the Bayesian ranking (no double counting) and from generated text.
"""
from __future__ import annotations

from causaltrace.knowledge import ERROR_CODES, SYMPTOMS, cause_label
from causaltrace.rag.store import get_store

MACHINE_TYPE_WORDS = {
    "centrifugal_pump": "centrifugal pump", "air_compressor": "screw air compressor",
    "conveyor_motor": "conveyor drive motor", "hydraulic_press": "hydraulic press", "generic": "machine",
}


def build_query(symptoms: list[str], error_codes: list[str], machine_type: str = "generic") -> str:
    parts = [MACHINE_TYPE_WORDS.get(machine_type, "machine")]
    parts += [SYMPTOMS.get(s, s).lower() for s in symptoms]
    parts += [f"{c} {ERROR_CODES[c]['description'].lower()}" for c in error_codes if c in ERROR_CODES]
    parts.append("troubleshooting possible causes and corrective action")
    return ", ".join(parts)


def retrieve_evidence(symptoms: list[str], error_codes: list[str], machine_type: str = "generic",
                      candidate_causes: list[str] | None = None, k: int | None = None) -> dict:
    query = build_query(symptoms, error_codes, machine_type)
    hits = get_store().search(query, k)
    candidates = set(candidate_causes or [])
    for h in hits:
        h["supports"] = [c for c in h["causes"] if not candidates or c in candidates]
        h["supports_labels"] = [cause_label(c) for c in h["supports"]]
    return {"query": query, "passages": hits}
