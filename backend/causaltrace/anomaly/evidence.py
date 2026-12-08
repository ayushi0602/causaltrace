"""Turn a window of sensor readings into symptom evidence for the Bayesian model.

Each symptom gets one of three states:
  True     - observed (statistic crosses the documented threshold)
  False    - checked and not observed
  None     - MISSING: the sensor has no data in the window, so nothing is inferred
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from causaltrace.anomaly.preprocess import build_features, robust_baseline, robust_z
from causaltrace.knowledge import PLAUSIBLE_RANGE, SENSORS

Z_THRESHOLD = 3.0           # robust z-score needed for a symptom
MISSING_FRACTION_FAULT = 0.2  # >=20 % dropouts in one sensor while others report -> implausible signal
STUCK_RUN = 6               # 6 identical consecutive readings (1 h) -> stuck sensor

# symptom -> (feature, statistic, direction)
RULES = {
    "high_temperature": ("temperature", "median", +1),
    "high_vibration": ("vibration", "median", +1),
    "pressure_drop": ("pressure", "median", -1),
    "pressure_fluctuation": ("pressure_rstd", "p90", +1),
    "speed_drop": ("speed", "median", -1),
    "speed_fluctuation": ("speed_rstd", "p90", +1),
}


def _stat(x: pd.Series, how: str) -> float:
    x = x.dropna()
    return float(np.median(x)) if how == "median" else float(np.percentile(x, 90))


def _longest_constant_run(x: pd.Series) -> int:
    v = x.dropna().to_numpy()
    best = run = 1 if len(v) else 0
    for a, b in zip(v[:-1], v[1:]):
        run = run + 1 if a == b else 1
        best = max(best, run)
    return best


def sensor_evidence(history: pd.DataFrame, start: str, end: str) -> dict[str, dict]:
    """Evidence for the window [start, end], judged against the machine's full history."""
    feats = build_features(history)
    z = robust_z(feats, robust_baseline(feats))
    mask = (history["timestamp"] >= pd.Timestamp(start)) & (history["timestamp"] <= pd.Timestamp(end))
    win, zwin = history[mask], z[mask]
    out: dict[str, dict] = {}
    for symptom, (feat, how, sign) in RULES.items():
        sensor = feat.split("_")[0]
        if len(win) == 0 or win[sensor].notna().sum() == 0:
            out[symptom] = {"value": None, "detail": f"No {sensor} data in the window: evidence missing (not inferred)."}
            continue
        val = _stat(zwin[feat], how)
        observed = val * sign >= Z_THRESHOLD
        out[symptom] = {"value": bool(observed), "statistic": round(val, 2),
                        "detail": f"{how} robust z of {feat.replace('_rstd', ' (1h rolling std)')} = {val:+.1f} "
                                  f"(threshold {'+' if sign > 0 else '-'}{Z_THRESHOLD:.0f})"}

    # Implausible / faulty signal: out-of-range values, heavy dropouts, or stuck values.
    reasons = []
    if len(win):
        for s in SENSORS:
            col = win[s]
            lo, hi = PLAUSIBLE_RANGE[s]
            n_out = int(((col < lo) | (col > hi)).sum())
            if n_out:
                reasons.append(f"{n_out} {s} reading(s) outside plausible range {lo:g}..{hi:g}")
            frac_missing = col.isna().mean()
            others_ok = any(win[o].notna().mean() > 0.9 for o in SENSORS if o != s)
            if frac_missing >= MISSING_FRACTION_FAULT and frac_missing < 1 and others_ok:
                reasons.append(f"{frac_missing:.0%} of {s} readings missing while other sensors report")
            if _longest_constant_run(col) >= STUCK_RUN:
                reasons.append(f"{s} stuck at a constant value for >= {STUCK_RUN} readings")
    if len(win) == 0:
        out["implausible_reading"] = {"value": None, "detail": "No readings in window."}
    else:
        out["implausible_reading"] = {"value": bool(reasons),
                                      "detail": "; ".join(reasons) if reasons else "All readings within plausible range, no dropouts or stuck values."}
    return out
