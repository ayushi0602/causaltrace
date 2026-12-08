"""Test configuration: every test session uses its own temporary data directory and DB."""
import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="causaltrace_test_"))
os.environ["CT_DATA_DIR"] = str(_TMP)
os.environ["CT_DB_PATH"] = str(_TMP / "test.db")
os.environ["CT_INDEX_DIR"] = str(_TMP / "index")
os.environ["CT_UPLOAD_DIR"] = str(_TMP / "uploads")
os.environ["CT_BOOTSTRAP_SAMPLE_DATA"] = "false"

import causaltrace  # noqa: E402,F401  (OpenMP env vars)
import pytest  # noqa: E402

from causaltrace import db  # noqa: E402


@pytest.fixture(scope="session")
def sample_dir() -> Path:
    from causaltrace.data_gen.documents import write_documents
    from causaltrace.data_gen.synthetic import generate_sample_data

    out = _TMP / "sample"
    if not (out / "sensor_readings.csv").exists():
        generate_sample_data(out)
        write_documents(out / "docs")
    return out


@pytest.fixture(scope="session")
def loaded_db(sample_dir):
    """Database with the full sample dataset loaded (sensors, logs, maintenance, docs, anomalies, incidents)."""
    from causaltrace.bootstrap import load_sample_data

    db.init_db()
    if not db.one("SELECT 1 AS x FROM sensor_readings LIMIT 1"):
        load_sample_data()
    return db
