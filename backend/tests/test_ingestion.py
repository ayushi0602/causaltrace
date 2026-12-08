import pandas as pd
import pytest

from causaltrace import db
from causaltrace.ingestion.parsers import (
    IngestionError, parse_log_csv, parse_log_text, parse_maintenance_csv, parse_sensor_csv,
)


def test_sensor_csv_aliases_and_validation():
    csv = (b"Machine,Time,Temp,RPM,vib,error_code\n"
           b"P-101,2026-11-01 00:00,61.2,1480,2.1,\n"
           b"P-101,not-a-date,61.0,1479,2.0,\n"
           b"P-101,2026-11-01 00:10,abc,1481,2.2,E101\n")
    res = parse_sensor_csv(csv)
    assert res.accepted == 2 and res.rejected == 1
    assert list(res.frame.columns) == ["machine_id", "timestamp", "temperature", "pressure", "vibration", "speed"]
    # pressure column absent -> stored as missing, never imputed
    assert res.frame["pressure"].isna().all()
    assert any("pressure" in w for w in res.warnings)
    assert pd.isna(res.frame.loc[1, "temperature"])
    assert res.log_events is not None and res.log_events.iloc[0]["error_code"] == "E101"


def test_sensor_csv_missing_required_column():
    with pytest.raises(IngestionError, match="machine_id"):
        parse_sensor_csv(b"timestamp,temperature\n2026-11-01 00:00,60\n")


def test_sensor_csv_flags_implausible_values():
    res = parse_sensor_csv(b"machine_id,timestamp,temperature\nP-101,2026-11-01 00:00,999\n")
    assert any("plausible" in w for w in res.warnings)


def test_log_text_pipe_and_free_text():
    text = ("# comment\n"
            "2026-11-08 09:10:00 | P-101 | WARN | E520 | Coolant flow below threshold\n"
            "2026-11-13 18:40:00 C-201 operator note: grinding noise near drive end\n"
            "garbage line without anything\n")
    res = parse_log_text(text)
    assert res.accepted == 2 and res.rejected == 1
    first, second = res.frame.iloc[0], res.frame.iloc[1]
    assert first["error_code"] == "E520" and first["machine_id"] == "P-101"
    assert second["machine_id"] == "C-201" and second["error_code"] is None and "grinding" in second["message"]


def test_log_csv_and_maintenance_csv():
    logs = parse_log_csv(b"timestamp,machine_id,error_code,message\n2026-11-01 01:00,P-102,E310,Pressure deviation\n")
    assert logs.frame.iloc[0]["level"] == "WARN"
    m = parse_maintenance_csv(b"date,machine_id,component,action\n2026-10-01,P-101,Lubrication system,Greased bearings\n")
    assert m.frame.iloc[0]["category"] == "lubrication"


def test_tabular_ingestion_stores_rows(sample_dir):
    from causaltrace.ingestion.service import ingest_tabular, register_known_machines

    db.init_db()
    register_known_machines()
    ds = ingest_tabular("sensor", "small.csv", b"machine_id,timestamp,temperature,pressure,vibration,speed\n"
                        b"X-900,2026-12-01 00:00,50,5,2,1000\nX-900,2026-12-01 00:10,51,5,2,1001\n")
    assert ds["status"] == "ingested" and ds["rows_accepted"] == 2
    assert db.one("SELECT machine_type FROM machines WHERE machine_id='X-900'")["machine_type"] == "generic"
    with pytest.raises(IngestionError):
        ingest_tabular("sensor", "bad.txt", b"hello")
    failed = db.one("SELECT * FROM datasets WHERE filename='bad.txt'")
    assert failed["status"] == "failed"
    # clean up so later sample-data tests start from the registry only
    db.execute("DELETE FROM sensor_readings WHERE machine_id='X-900'")
    db.execute("DELETE FROM machines WHERE machine_id='X-900'")
    db.execute("DELETE FROM datasets")


def test_sample_data_is_reproducible(tmp_path):
    from causaltrace.data_gen.synthetic import generate_sample_data

    generate_sample_data(tmp_path / "a", seed=7)
    generate_sample_data(tmp_path / "b", seed=7)
    a = (tmp_path / "a" / "sensor_readings.csv").read_bytes()
    b = (tmp_path / "b" / "sensor_readings.csv").read_bytes()
    assert a == b
