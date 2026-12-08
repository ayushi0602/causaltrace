"""Reproducible SYNTHETIC data generator: sensor readings, logs, maintenance history.

All data produced here is synthetic. Fault patterns are simple physical-style
signatures (ramps, oscillations, drops), chosen so the demo is realistic enough
to investigate, not to model any specific real machine.
"""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from causaltrace.data_gen.scenarios import DATA_DAYS, DATA_START, FREQ_MINUTES, SCENARIOS
from causaltrace.knowledge import BASELINES, ERROR_CODES, MACHINES, SENSORS

MACHINE_TYPE = {m["machine_id"]: m["machine_type"] for m in MACHINES}


# ---------------------------------------------------------------- sensors
def simulate_normal(machine_type: str, start: str, periods: int, rng: np.random.Generator) -> pd.DataFrame:
    """Normal operation: AR(1) noise around the baseline plus a daily temperature cycle."""
    ts = pd.date_range(start, periods=periods, freq=f"{FREQ_MINUTES}min")
    base = BASELINES[machine_type]
    out = {"timestamp": ts}
    phi = 0.8
    for s in SENSORS:
        mean, std = base[s]
        innov = rng.standard_t(df=6, size=periods) * std * np.sqrt(1 - phi**2) * 0.85
        x = np.zeros(periods)
        for i in range(1, periods):
            x[i] = phi * x[i - 1] + innov[i]
        out[s] = mean + x
    hours = ts.hour + ts.minute / 60
    out["temperature"] = out["temperature"] + 1.0 * np.sin(2 * np.pi * (hours - 9) / 24)
    return pd.DataFrame(out)


def inject_fault(df: pd.DataFrame, start_idx: int, n: int, cause: str, machine_type: str,
                 severity: float, rng: np.random.Generator) -> pd.DataFrame:
    """Overwrite rows [start_idx, start_idx+n) with the signature of `cause`."""
    base = BASELINES[machine_type]
    idx = np.arange(start_idx, min(start_idx + n, len(df)))
    n = len(idx)
    t = np.arange(n)
    ramp = np.minimum(1.0, (t + 1) / max(1, 0.4 * n))  # rises over first 40 %, then plateau
    s = severity
    temp = df["temperature"].to_numpy(copy=True)
    pres = df["pressure"].to_numpy(copy=True)
    vib = df["vibration"].to_numpy(copy=True)
    spd = df["speed"].to_numpy(copy=True)
    p_mean, sp_mean = base["pressure"][0], base["speed"][0]

    if cause == "cooling_failure":
        temp[idx] += 18 * s * ramp
    elif cause == "lubrication_deficiency":
        temp[idx] += 10 * s * ramp
        vib[idx] *= 1 + 1.3 * s * ramp
    elif cause == "bearing_wear":
        vib[idx] *= 1 + 1.8 * s * ramp
        spikes = rng.random(n) < 0.15
        vib[idx[spikes]] += 2.0 * base["vibration"][0] * s
        temp[idx] += 2.5 * s * ramp
    elif cause == "shaft_misalignment":
        vib[idx] *= 1 + 1.2 * s * ramp
        spd[idx] += 0.012 * sp_mean * s * np.sin(2 * np.pi * t / 3) * ramp
        temp[idx] += 1.5 * s * ramp
    elif cause == "valve_malfunction":
        hunting = np.sign(np.sin(2 * np.pi * t / 4 + 0.3)) * (0.7 + 0.3 * rng.random(n))
        pres[idx] += 0.10 * p_mean * s * hunting * ramp
    elif cause == "seal_leakage":
        pres[idx] -= 0.12 * p_mean * s * ramp
        pres[idx] += 0.03 * p_mean * s * rng.standard_normal(n) * ramp
    elif cause == "motor_overload":
        spd[idx] -= 0.045 * sp_mean * s * ramp
        temp[idx] += 12 * s * ramp
        vib[idx] *= 1 + 0.2 * ramp
    elif cause == "sensor_fault":
        u = rng.random(n)
        temp[idx[u < 0.30]] = rng.uniform(160, 220, size=(u < 0.30).sum())  # implausible spikes
        temp[idx[(u >= 0.30) & (u < 0.50)]] = np.nan  # dropouts
    else:
        raise ValueError(f"unknown cause {cause}")

    df = df.copy()
    df["temperature"], df["pressure"], df["vibration"], df["speed"] = temp, pres, vib, spd
    return df


# ---------------------------------------------------------------- logs
LOG_TEMPLATES = {
    "E101": ("WARN", "Over-temperature warning: casing temperature above alarm limit"),
    "E205": ("WARN", "Vibration limit exceeded on drive-end bearing"),
    "E310": ("WARN", "Discharge pressure deviation outside control band"),
    "E330": ("ERROR", "Low circuit pressure, leak suspected"),
    "E412": ("WARN", "Lubricant flow low at bearing housing"),
    "E520": ("ERROR", "Coolant flow below threshold"),
    "E615": ("ERROR", "Temperature sensor signal fault (out of range / no signal)"),
    "E701": ("ERROR", "Motor overcurrent trip warning"),
}


def scenario_log_lines(machine_id: str, start: pd.Timestamp, hours: float, codes: list[str],
                       rng: np.random.Generator, emit_prob: float = 1.0) -> list[dict]:
    """Error-code log entries during a fault. Codes may be dropped with prob 1-emit_prob."""
    events = []
    for k, code in enumerate(codes):
        if rng.random() > emit_prob:
            continue
        t = start + timedelta(hours=hours * (0.3 + 0.1 * k))
        while t < start + timedelta(hours=hours):
            level, msg = LOG_TEMPLATES[code]
            events.append({"timestamp": t, "machine_id": machine_id, "level": level, "error_code": code, "message": msg})
            t += timedelta(minutes=int(rng.integers(90, 150)))
    return events


def routine_logs(machine_id: str, start: pd.Timestamp, days: int) -> list[dict]:
    events = []
    for d in range(days):
        for h in (6, 14, 22):
            t = start + timedelta(days=d, hours=h)
            events.append({"timestamp": t, "machine_id": machine_id, "level": "INFO", "error_code": None,
                           "message": "Shift handover: status normal"})
    return events


# ---------------------------------------------------------------- maintenance
def maintenance_history(machine_id: str, rng: np.random.Generator, end: pd.Timestamp) -> list[dict]:
    """Routine maintenance from 2025-06-01 until `end` on regular cadences with jitter."""
    start = pd.Timestamp("2025-06-01")
    ev: list[dict] = []

    def cadence(every: int, jitter: int, component: str, action: str):
        t = start + timedelta(days=int(rng.integers(0, every)))
        while t < end:
            ev.append({"date": t.normalize(), "machine_id": machine_id, "component": component, "action": action})
            t += timedelta(days=every + int(rng.integers(-jitter, jitter + 1)))

    cadence(21, 3, "Lubrication system", "Lubrication: greased bearings per schedule")
    cadence(60, 5, "Cooling system", "Cooling service: cleaned coolant filter and checked fan")
    cadence(30, 2, "General", "Routine inspection: visual check, no defects")
    cadence(120, 10, "Instrumentation", "Sensor calibration check")
    # one bearing replacement in the history, recent enough not to be "aged"
    ev.append({"date": (end - timedelta(days=int(rng.integers(120, 250)))).normalize(), "machine_id": machine_id,
               "component": "Bearing assembly", "action": "Bearing replacement: replaced bearing (preventive)"})
    return ev


def _enforce(ev: list[dict], machine_id: str, category_word: str, at: pd.Timestamp, days_ago: int,
             component: str, action: str) -> list[dict]:
    """Remove `category_word` events in (at-days_ago-?, at] and place one exactly days_ago before `at`."""
    cutoff = at - timedelta(days=days_ago)
    kept = [e for e in ev if not (e["machine_id"] == machine_id and category_word in e["action"].lower()
                                  and cutoff - timedelta(days=1) < e["date"] <= at)]
    if category_word == "bearing":
        kept = [e for e in kept if not (e["machine_id"] == machine_id and "bearing" in e["action"].lower())]
    kept.append({"date": cutoff.normalize(), "machine_id": machine_id, "component": component, "action": action})
    return kept


# ---------------------------------------------------------------- sample dataset
def generate_sample_data(out_dir: Path, seed: int = 7) -> dict:
    """Write the full synthetic sample dataset to out_dir. Deterministic for a given seed."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    periods = DATA_DAYS * 24 * 60 // FREQ_MINUTES
    t0 = pd.Timestamp(DATA_START)
    frames, labels, logs, maint = [], [], [], []
    end = t0 + timedelta(days=DATA_DAYS)

    for m in MACHINES:
        mid, mtype = m["machine_id"], m["machine_type"]
        df = simulate_normal(mtype, DATA_START, periods, rng)
        lab = pd.DataFrame({"machine_id": mid, "timestamp": df["timestamp"], "is_injected_anomaly": 0, "scenario_id": ""})
        for sc in [s for s in SCENARIOS if s["machine_id"] == mid]:
            st = pd.Timestamp(sc["start"])
            i0 = int((st - t0) / timedelta(minutes=FREQ_MINUTES))
            n = int(sc["hours"] * 60 / FREQ_MINUTES)
            df = inject_fault(df, i0, n, sc["cause"], mtype, sc["severity"], rng)
            lab.loc[i0:i0 + n - 1, "is_injected_anomaly"] = 1
            lab.loc[i0:i0 + n - 1, "scenario_id"] = sc["id"]
            logs += scenario_log_lines(mid, st, sc["hours"], sc["codes"], rng)
        df.insert(0, "machine_id", mid)
        frames.append(df)
        labels.append(lab)
        logs += routine_logs(mid, t0, DATA_DAYS)
        maint += maintenance_history(mid, rng, end)

    # Scenario-specific maintenance context and post-incident fixes.
    for sc in SCENARIOS:
        mid, st = sc["machine_id"], pd.Timestamp(sc["start"])
        mc = sc["maintenance"]
        if "cooling_service_days_ago" in mc:
            maint = _enforce(maint, mid, "cooling", st, mc["cooling_service_days_ago"], "Cooling system",
                             "Cooling service: cleaned coolant filter and checked fan")
        if "lubrication_days_ago" in mc:
            maint = _enforce(maint, mid, "lubrication", st, mc["lubrication_days_ago"], "Lubrication system",
                             "Lubrication: greased bearings per schedule")
        if "bearing_days_ago" in mc:
            maint = _enforce(maint, mid, "bearing", st, mc["bearing_days_ago"], "Bearing assembly",
                             "Bearing replacement: replaced bearing (preventive)")
        if "valve_work_days_ago" in mc:
            maint.append({"date": (st - timedelta(days=mc["valve_work_days_ago"])).normalize(), "machine_id": mid,
                          "component": "Discharge valve", "action": "Valve work: actuator overhaul and refit"})
        comp, action = sc["fix"]
        maint.append({"date": (st + timedelta(hours=sc["hours"] + 4)).normalize(), "machine_id": mid,
                      "component": comp, "action": f"Corrective: {action}"})
    # Keep only events inside the data period.
    maint = [e for e in maint if e["date"] <= end]

    # Nuisance events: short warnings with no real fault behind them (realistic alarm noise).
    for mid, when, code in [("P-102", "2026-11-03 02:20:00", "E205"), ("C-201", "2026-11-19 18:40:00", "E101"),
                            ("H-401", "2026-11-10 07:10:00", "E310"), ("M-301", "2026-11-28 12:30:00", "E412")]:
        level, msg = LOG_TEMPLATES[code]
        logs.append({"timestamp": pd.Timestamp(when), "machine_id": mid, "level": level, "error_code": code,
                     "message": msg + " (cleared after 5 min)"})

    sensors = pd.concat(frames, ignore_index=True)
    sensors[SENSORS] = sensors[SENSORS].round(3)
    sensors["timestamp"] = sensors["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    sensors.to_csv(out_dir / "sensor_readings.csv", index=False)

    lab = pd.concat(labels, ignore_index=True)
    lab["timestamp"] = pd.to_datetime(lab["timestamp"]).dt.strftime("%Y-%m-%d %H:%M:%S")
    lab.to_csv(out_dir / "sensor_labels.csv", index=False)

    logs.sort(key=lambda e: (e["timestamp"], e["machine_id"]))
    with open(out_dir / "operational_logs.txt", "w") as f:
        f.write("# SYNTHETIC operational log generated for the CausalTrace demo\n")
        f.write("# format: timestamp | machine_id | level | error_code | message\n")
        for e in logs:
            f.write(f"{e['timestamp']:%Y-%m-%d %H:%M:%S} | {e['machine_id']} | {e['level']} | "
                    f"{e['error_code'] or '-'} | {e['message']}\n")
        # a couple of free-text operator notes (parsed with regex fallback)
        f.write("2026-11-13 18:40:00 C-201 operator note: audible grinding noise near drive end\n")
        f.write("2026-11-21 09:15:00 M-301 operator note: motor housing hot to touch, grease looks dark\n")

    md = pd.DataFrame(maint).sort_values(["date", "machine_id"])
    md["date"] = pd.to_datetime(md["date"]).dt.strftime("%Y-%m-%d")
    md["technician"] = [f"T{(i % 6) + 1:02d}" for i in range(len(md))]
    md[["date", "machine_id", "component", "action", "technician"]].to_csv(out_dir / "maintenance_log.csv", index=False)

    with open(out_dir / "scenario_labels.json", "w") as f:
        json.dump({"note": "SYNTHETIC ground truth used only for evaluation", "scenarios": SCENARIOS}, f, indent=2)

    return {"sensor_rows": len(sensors), "log_lines": len(logs) + 2, "maintenance_rows": len(md),
            "scenarios": len(SCENARIOS), "codes": sorted(ERROR_CODES)}
