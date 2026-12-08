import json

import numpy as np
import pandas as pd
import pytest

from causaltrace.anomaly.detector import detect, find_episodes, severity
from causaltrace.anomaly.evidence import sensor_evidence
from causaltrace.anomaly.preprocess import build_features, robust_baseline
from causaltrace.data_gen.synthetic import inject_fault, simulate_normal

COLS = ["timestamp", "temperature", "pressure", "vibration", "speed"]


def _machine(sample_dir, mid):
    df = pd.read_csv(sample_dir / "sensor_readings.csv", parse_dates=["timestamp"])
    return df[df.machine_id == mid].reset_index(drop=True)[COLS]


def test_features_and_baseline_are_robust():
    rng = np.random.default_rng(0)
    df = simulate_normal("centrifugal_pump", "2026-01-01", 500, rng)
    f = build_features(df)
    assert {"pressure_rstd", "speed_rstd"} <= set(f.columns)
    base = robust_baseline(f)
    assert abs(base["temperature"][0] - 62.0) < 1.5  # median near the nominal baseline


def test_detects_injected_fault_and_reports_contributions():
    rng = np.random.default_rng(1)
    df = simulate_normal("centrifugal_pump", "2026-01-01", 1000, rng)
    df = inject_fault(df, 600, 60, "cooling_failure", "centrifugal_pump", 1.0, rng)
    # contamination caps how many points can be flagged: 60 faulty of 1000 -> 6 %
    r = detect(df, contamination=0.06)
    flagged = r.iloc[630:660]["is_anomaly"].mean()   # plateau of the fault
    assert flagged > 0.8
    assert r.iloc[:500]["is_anomaly"].mean() < 0.05
    row = r.iloc[650]
    contribs = {c: row[f"c_{c}"] for c in ["temperature", "pressure", "vibration", "speed"]}
    assert max(contribs, key=contribs.get) == "temperature"
    eps = find_episodes(r)
    assert any(e["start"] <= str(df.timestamp[650]) <= e["end"] and "temperature" in e["top_parameters"] for e in eps)


def test_missing_values_do_not_create_anomalies():
    rng = np.random.default_rng(2)
    df = simulate_normal("air_compressor", "2026-01-01", 400, rng)
    df.loc[100:140, "pressure"] = np.nan
    r = detect(df)
    assert r.iloc[100:140]["is_anomaly"].mean() < 0.1


def test_too_few_rows_raises():
    rng = np.random.default_rng(3)
    with pytest.raises(ValueError):
        detect(simulate_normal("centrifugal_pump", "2026-01-01", 10, rng))


def test_severity_rule():
    assert severity(40, 2) == "high" and severity(12, 3) == "medium" and severity(6, 3) == "low"


EXPECTED = {
    "S1": {"high_temperature"}, "S2": {"high_vibration"}, "S3": {"pressure_fluctuation"},
    "S4": {"high_temperature", "high_vibration"}, "S5": {"pressure_drop", "pressure_fluctuation"},
    "S6": {"implausible_reading"}, "S7": {"high_temperature", "speed_drop"},
}


def test_sensor_evidence_matches_scenario_signatures(sample_dir):
    scenarios = json.loads((sample_dir / "scenario_labels.json").read_text())["scenarios"]
    for sc in scenarios:
        hist = _machine(sample_dir, sc["machine_id"])
        st = pd.Timestamp(sc["start"])
        ev = sensor_evidence(hist, str(st), str(st + pd.Timedelta(hours=sc["hours"])))
        observed = {k for k, v in ev.items() if v["value"]}
        assert EXPECTED[sc["id"]] <= observed, (sc["id"], observed)


def test_missing_sensor_gives_missing_evidence(sample_dir):
    hist = _machine(sample_dir, "P-101")
    hist.loc[(hist.timestamp >= "2026-11-08 06:00") & (hist.timestamp <= "2026-11-08 16:00"), "vibration"] = np.nan
    ev = sensor_evidence(hist, "2026-11-08 06:00", "2026-11-08 16:00")
    assert ev["high_vibration"]["value"] is None
    assert "missing" in ev["high_vibration"]["detail"]
