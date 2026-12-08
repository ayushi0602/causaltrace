"""Sensor preprocessing: load readings, build features, robust per-machine baselines."""
from __future__ import annotations

import numpy as np
import pandas as pd

from causaltrace import db
from causaltrace.knowledge import PLAUSIBLE_RANGE, SENSORS

ROLL_WINDOW = 6    # 6 x 10 min = 1 hour
SMOOTH_WINDOW = 3  # 30 min
FEATURES = SENSORS + ["pressure_rstd", "speed_rstd"]
FEATURE_TO_SENSOR = {"pressure_rstd": "pressure", "speed_rstd": "speed"}
FEATURE_LABEL = {
    "temperature": "temperature", "pressure": "pressure level", "vibration": "vibration",
    "speed": "speed", "pressure_rstd": "pressure fluctuation", "speed_rstd": "speed oscillation",
}


def load_sensor_frame(machine_id: str, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    sql = "SELECT timestamp, temperature, pressure, vibration, speed FROM sensor_readings WHERE machine_id=?"
    params: list = [machine_id]
    if start:
        sql += " AND timestamp >= ?"
        params.append(start)
    if end:
        sql += " AND timestamp <= ?"
        params.append(end)
    df = pd.DataFrame(db.rows(sql + " ORDER BY timestamp", params), columns=["timestamp", *SENSORS])
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    for s in SENSORS:
        df[s] = pd.to_numeric(df[s], errors="coerce")
    return df.reset_index(drop=True)


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Raw sensors plus log 1-hour rolling standard deviation of pressure and speed.

    Rolling std turns 'oscillation' into a level a tree model can isolate.
    Missing values stay NaN here; the detector decides how to handle them.
    """
    f = df[["timestamp", *SENSORS]].copy()
    # 30-min trailing rolling median of the levels: a sustained fault survives,
    # a single noisy reading does not. Out-of-range spikes are kept raw so faulty
    # signals (e.g. 200 C from a broken sensor) are never smoothed away.
    for s in SENSORS:
        med = f[s].rolling(SMOOTH_WINDOW, min_periods=1).median()
        raw_out = (f[s] < PLAUSIBLE_RANGE[s][0]) | (f[s] > PLAUSIBLE_RANGE[s][1])
        f[s] = med.where(~raw_out, f[s]).where(df[s].notna())
    # log of the rolling std: rolling std is heavily right-skewed under normal
    # noise; the log makes "normal" wobble compact so only real oscillation stands out.
    f["pressure_rstd"] = np.log(df["pressure"].rolling(ROLL_WINDOW, min_periods=2).std() + 1e-6)
    f["speed_rstd"] = np.log(df["speed"].rolling(ROLL_WINDOW, min_periods=2).std() + 1e-6)
    return f


def robust_baseline(features: pd.DataFrame) -> dict[str, tuple[float, float]]:
    """Median and scaled MAD for each feature. Robust to the anomalies themselves."""
    out = {}
    for c in FEATURES:
        x = features[c].dropna().to_numpy()
        if len(x) == 0:
            out[c] = (0.0, 1.0)
            continue
        med = float(np.median(x))
        mad = float(np.median(np.abs(x - med))) * 1.4826
        out[c] = (med, mad if mad > 1e-9 else (float(np.std(x)) or 1.0))
    return out


def robust_z(features: pd.DataFrame, baseline: dict[str, tuple[float, float]]) -> pd.DataFrame:
    return pd.DataFrame({c: (features[c] - baseline[c][0]) / baseline[c][1] for c in FEATURES})
