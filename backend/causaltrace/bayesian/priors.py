"""Prior storage and feedback-driven updates (SQLite).

Priors are stored as pseudo-counts (a Dirichlet distribution):
    prior(c) = count(c) / Σ counts
Initial counts = documented prior × equivalent sample size (default 20), i.e.
the documented priors are worth "20 imaginary past incidents". Each reviewed
incident with a known actual cause adds `feedback_prior_weight` (default 1) to
that cause. Every change is written to prior_history with its reason.
"""
from __future__ import annotations

from causaltrace import db
from causaltrace.bayesian.spec import CAUSES, PRIORS
from causaltrace.config import get_settings


def ensure_priors() -> None:
    if db.one("SELECT 1 AS x FROM bayes_priors LIMIT 1"):
        return
    ess = get_settings().prior_equivalent_sample_size
    with db.get_conn() as conn:
        for c in CAUSES:
            conn.execute("INSERT INTO bayes_priors (cause, pseudo_count) VALUES (?,?)", (c, PRIORS[c] * ess))
            conn.execute(
                "INSERT INTO prior_history (cause, old_prior, new_prior, reason, feedback_id, created_at) VALUES (?,?,?,?,?,?)",
                (c, PRIORS[c], PRIORS[c], "Initialised from documented illustrative prior (bayesian/spec.py)", None, db.now_iso()),
            )


def current_priors() -> dict[str, float]:
    ensure_priors()
    counts = {r["cause"]: r["pseudo_count"] for r in db.rows("SELECT cause, pseudo_count FROM bayes_priors")}
    total = sum(counts.values())
    return {c: counts[c] / total for c in CAUSES}


def apply_feedback_update(actual_cause: str, feedback_id: int, reason: str) -> list[dict]:
    """Add evidence for `actual_cause`; record old/new prior of every cause that changed."""
    if actual_cause not in CAUSES:
        raise ValueError(f"Unknown cause '{actual_cause}'")
    before = current_priors()
    db.execute("UPDATE bayes_priors SET pseudo_count = pseudo_count + ? WHERE cause=?",
               (get_settings().feedback_prior_weight, actual_cause))
    after = current_priors()
    changes = []
    with db.get_conn() as conn:
        for c in CAUSES:
            if abs(after[c] - before[c]) > 1e-12:
                conn.execute(
                    "INSERT INTO prior_history (cause, old_prior, new_prior, reason, feedback_id, created_at) VALUES (?,?,?,?,?,?)",
                    (c, before[c], after[c], reason, feedback_id, db.now_iso()),
                )
                changes.append({"cause": c, "old_prior": round(before[c], 4), "new_prior": round(after[c], 4)})
    return changes


def reset_priors() -> None:
    db.execute("DELETE FROM bayes_priors")
    ensure_priors()
