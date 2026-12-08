"""Isolation Forest anomaly detection with per-parameter contribution scores.

One model per machine, trained on that machine's own history (unsupervised).
Contributions are a simple, explainable deviation share: |robust z| of each
feature divided by the sum over features. They are NOT SHAP values.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from causaltrace import db
from causaltrace.anomaly.preprocess import (
    FEATURE_LABEL, FEATURES, build_features, load_sensor_frame, robust_baseline, robust_z,
)
from causaltrace.config import get_settings

log = logging.getLogger(__name__)

EPISODE_GAP = 9         # normal points (up to 90 min) allowed inside one episode; IF often misses parts of a long fault
EPISODE_MIN_POINTS = 6  # an episode must last >= 1 hour
# Model input features. speed_rstd is left out of the model (it mostly adds
# noise-driven false alarms on this data) but is still used as symptom evidence.
MODEL_FEATURES = ["temperature", "pressure", "vibration", "speed", "pressure_rstd"]


def detect(df: pd.DataFrame, contamination: float | None = None, random_state: int | None = None) -> pd.DataFrame:
    """Score every reading. Returns the input with score, is_anomaly, z-scores and contributions."""
    s = get_settings()
    if len(df) < 20:
        raise ValueError("Need at least 20 readings to fit Isolation Forest.")
    feats = build_features(df)
    base = robust_baseline(feats)
    z = robust_z(feats, base)
    # Isolation Forest cannot take NaN. Missing values are set to the baseline
    # (z = 0) for the model only, so a gap never creates a fake anomaly.
    X = z[MODEL_FEATURES].fillna(0.0).clip(-50, 50).to_numpy()
    # Small sub-samples (128) reduce "masking": a long fault forms a dense
    # cluster that larger sub-samples fail to isolate quickly.
    model = IsolationForest(
        n_estimators=300,
        max_samples=min(128, len(X)),
        contamination=contamination if contamination is not None else s.anomaly_contamination,
        random_state=random_state if random_state is not None else s.anomaly_random_state,
    )
    model.fit(X)
    out = df.copy()
    out["score"] = -model.decision_function(X)  # > 0 means flagged as anomalous
    out["is_anomaly"] = model.predict(X) == -1
    absz = z.abs().fillna(0.0)
    share = absz.div(absz.sum(axis=1).replace(0, 1), axis=0)
    for c in FEATURES:
        out[f"z_{c}"] = z[c]
        out[f"c_{c}"] = share[c]
    return out


def contributions_of(row: pd.Series) -> dict[str, float]:
    return {c: round(float(row[f"c_{c}"]), 3) for c in FEATURES}


def top_contributors(contrib: dict[str, float], k: int = 3) -> list[str]:
    return [FEATURE_LABEL[c] for c, v in sorted(contrib.items(), key=lambda kv: -kv[1])[:k] if v > 0.05]


def find_episodes(result: pd.DataFrame) -> list[dict]:
    """Group anomalous points into episodes (consecutive runs allowing short gaps)."""
    idx = np.flatnonzero(result["is_anomaly"].to_numpy())
    episodes, run = [], []
    for i in idx:
        if run and i - run[-1] > EPISODE_GAP + 1:
            episodes.append(run)
            run = []
        run.append(i)
    if run:
        episodes.append(run)
    out = []
    for r in episodes:
        if len(r) < EPISODE_MIN_POINTS:
            continue
        seg = result.iloc[r]
        mean_c = {c: float(seg[f"c_{c}"].mean()) for c in FEATURES}
        peak_dev = float(np.nanmax(np.abs(seg[[f"z_{c}" for c in FEATURES]].to_numpy())))
        out.append({
            "start": seg["timestamp"].iloc[0].strftime("%Y-%m-%d %H:%M:%S"),
            "end": seg["timestamp"].iloc[-1].strftime("%Y-%m-%d %H:%M:%S"),
            "points": len(r),
            "peak_score": round(float(seg["score"].max()), 4),
            "peak_deviation": round(peak_dev, 2) if np.isfinite(peak_dev) else None,
            "contributions": {k: round(v, 3) for k, v in mean_c.items()},
            "top_parameters": top_contributors(mean_c),
            "severity": severity(len(r), peak_dev),
        })
    return out


def severity(points: int, peak_dev: float) -> str:
    """Simple documented rule: large deviation or long duration -> higher severity."""
    if peak_dev >= 8 or points >= 36:
        return "high"
    if peak_dev >= 5 or points >= 12:
        return "medium"
    return "low"


def run_for_machine(machine_id: str) -> dict:
    df = load_sensor_frame(machine_id)
    if len(df) < 20:
        return {"machine_id": machine_id, "readings": len(df), "anomalies": 0, "episodes": [], "skipped": True}
    res = detect(df)
    ts = res["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    with db.get_conn() as conn:
        conn.execute("DELETE FROM anomaly_results WHERE machine_id=?", (machine_id,))
        conn.executemany(
            "INSERT INTO anomaly_results (machine_id, timestamp, score, is_anomaly, contributions) VALUES (?,?,?,?,?)",
            [(machine_id, t, round(float(sc), 5), int(a), db.dumps(contributions_of(r)))
             for t, sc, a, (_, r) in zip(ts, res["score"], res["is_anomaly"], res.iterrows())],
        )
    episodes = find_episodes(res)
    created = sync_incidents(machine_id, episodes)
    log.info("Anomaly detection %s: %d readings, %d anomalies, %d episodes", machine_id, len(res),
             int(res["is_anomaly"].sum()), len(episodes))
    return {"machine_id": machine_id, "readings": len(res), "anomalies": int(res["is_anomaly"].sum()),
            "episodes": episodes, "incidents_created": created, "skipped": False}


def run_all() -> list[dict]:
    return [run_for_machine(m["machine_id"]) for m in db.rows("SELECT machine_id FROM machines ORDER BY machine_id")]


def sync_incidents(machine_id: str, episodes: list[dict]) -> int:
    """Create an 'open' incident for each new episode that does not overlap an existing incident."""
    machine = db.one("SELECT name FROM machines WHERE machine_id=?", (machine_id,))
    name = machine["name"] if machine else machine_id
    created = 0
    for ep in episodes:
        overlap = db.one("SELECT id FROM incidents WHERE machine_id=? AND start_ts<=? AND end_ts>=?",
                         (machine_id, ep["end"], ep["start"]))
        if overlap:
            continue
        params = ", ".join(ep["top_parameters"][:2]) or "multi-parameter"
        db.execute(
            "INSERT INTO incidents (machine_id, title, start_ts, end_ts, severity, status, anomaly_count, peak_score, source, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (machine_id, f"Anomalous {params} on {name}", ep["start"], ep["end"], ep["severity"], "open",
             ep["points"], ep["peak_score"], "detected", db.now_iso()),
        )
        created += 1
    return created


def stored_results(machine_id: str, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    sql = "SELECT timestamp, score, is_anomaly, contributions FROM anomaly_results WHERE machine_id=?"
    params: list = [machine_id]
    if start:
        sql += " AND timestamp >= ?"
        params.append(start)
    if end:
        sql += " AND timestamp <= ?"
        params.append(end)
    return pd.DataFrame(db.rows(sql + " ORDER BY timestamp", params), columns=["timestamp", "score", "is_anomaly", "contributions"])
