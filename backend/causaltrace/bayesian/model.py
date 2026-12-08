"""Naive Bayes root cause ranking (transparent custom implementation).

    P(cause | evidence)  ∝  P(cause) × Π_i P(e_i | cause)

Assumptions (stated so they can be questioned):
  * exactly one root cause per incident (causes are mutually exclusive);
  * observations are conditionally independent given the cause.
Missing evidence (value None) is simply left out of the product. In a naive
Bayes model that is exact marginalisation: Σ_e P(e|c) = 1, so an unobserved
variable has no effect. Nothing is imputed or invented.
"""
from __future__ import annotations

import math

from causaltrace.bayesian.spec import CAUSES, LIKELIHOODS, PRIORS, VARIABLES
from causaltrace.knowledge import cause_label


NO_EVIDENCE = "insufficient evidence: no abnormal symptom or error code observed, so no cause is suggested"


def confidence_label(posterior: float, margin: float, has_abnormal: bool = True) -> str:
    if not has_abnormal:
        return NO_EVIDENCE
    if posterior >= 0.7 and margin >= 0.3:
        return "strongly supported hypothesis (not confirmed)"
    if posterior >= 0.4:
        return "probable hypothesis (not confirmed)"
    return "uncertain: evidence does not single out one cause"


def rank_causes(evidence: dict[str, bool | None], priors: dict[str, float] | None = None) -> dict:
    """Return posteriors, per-observation influence and bookkeeping of used/missing evidence."""
    priors = priors or PRIORS
    unknown = [k for k in evidence if k not in LIKELIHOODS]
    if unknown:
        raise ValueError(f"Unknown evidence variable(s): {unknown}")
    observed = {k: bool(v) for k, v in evidence.items() if v is not None}
    missing = sorted([k for k, v in evidence.items() if v is None] + [k for k in VARIABLES if k not in evidence])

    logp = {}
    for c in CAUSES:
        lp = math.log(priors[c])
        for var, val in observed.items():
            p = LIKELIHOODS[var][c]
            lp += math.log(p if val else 1 - p)
        logp[c] = lp
    mx = max(logp.values())
    unnorm = {c: math.exp(v - mx) for c, v in logp.items()}
    z = sum(unnorm.values())
    post = {c: unnorm[c] / z for c in CAUSES}
    ranking = sorted(CAUSES, key=lambda c: -post[c])
    top = ranking[0]

    def lik(var: str, c: str) -> float:
        p = LIKELIHOODS[var][c]
        return p if observed[var] else 1 - p

    # Influence of each observation on the top cause vs. all other causes
    # (log10 likelihood ratio, prior-weighted alternative). Positive = supports top cause.
    others = [c for c in CAUSES if c != top]
    w = sum(priors[c] for c in others)
    influences = []
    for var in observed:
        alt = sum(priors[c] * lik(var, c) for c in others) / w
        lr = lik(var, top) / alt
        influences.append({
            "variable": var, "observed": observed[var], "description": VARIABLES[var][1], "group": VARIABLES[var][0],
            "p_given_top": round(lik(var, top), 3), "p_given_others": round(alt, 3),
            "log10_lr": round(math.log10(lr), 3),
            "effect": "supports" if lr > 1.05 else "weakens" if lr < 0.95 else "neutral",
        })
    influences.sort(key=lambda d: -abs(d["log10_lr"]))

    def for_against(c: str) -> tuple[list[str], list[str]]:
        """Observations that favour / disfavour cause c compared with the other causes (LR > 1.5 / < 0.67)."""
        rest = [x for x in CAUSES if x != c]
        wr = sum(priors[x] for x in rest)
        sup, against = [], []
        for var in observed:
            lr = lik(var, c) / (sum(priors[x] * lik(var, x) for x in rest) / wr)
            if lr > 1.5:
                sup.append(var)
            elif lr < 0.67:
                against.append(var)
        return sup, against

    margin = post[ranking[0]] - post[ranking[1]]
    # Only maintenance flags or "absent" observations are not enough to name a cause.
    has_abnormal = any(val and VARIABLES[var][0] in ("sensor", "error_code") for var, val in observed.items())
    ranked = []
    for c in ranking:
        sup, against = for_against(c)
        ranked.append({"cause": c, "label": cause_label(c), "prior": round(priors[c], 4), "posterior": round(post[c], 4),
                       "factors": {v: round(lik(v, c), 3) for v in observed}, "supporting": sup, "against": against})
    return {
        "ranking": ranked,
        "top_cause": top,
        "top_posterior": round(post[top], 4),
        "margin": round(margin, 4),
        "confidence": confidence_label(post[top], margin, has_abnormal),
        "has_abnormal_evidence": has_abnormal,
        "influences": influences,
        "observed": observed,
        "missing": missing,
        "assumptions": ["Single root cause per incident", "Observations conditionally independent given the cause",
                        "Missing evidence is excluded, not imputed",
                        "Probabilities are illustrative, not validated industrial probabilities"],
    }
