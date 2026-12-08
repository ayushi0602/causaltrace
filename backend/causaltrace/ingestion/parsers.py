"""Pure parsing + validation functions (no database access), easy to unit test."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from causaltrace.knowledge import PLAUSIBLE_RANGE, SENSORS, categorize_maintenance


class IngestionError(ValueError):
    """Raised when a file cannot be ingested at all (wrong format, missing columns)."""


@dataclass
class ParseResult:
    frame: pd.DataFrame
    accepted: int
    rejected: int
    warnings: list[str] = field(default_factory=list)
    log_events: pd.DataFrame | None = None        # error codes found inside a sensor CSV
    maintenance: pd.DataFrame | None = None       # maintenance events found inside a sensor CSV


COLUMN_ALIASES = {
    "machine": "machine_id", "machineid": "machine_id", "machine_id": "machine_id", "asset": "machine_id", "asset_id": "machine_id",
    "time": "timestamp", "datetime": "timestamp", "timestamp": "timestamp", "date_time": "timestamp", "ts": "timestamp",
    "temp": "temperature", "temperature": "temperature", "temperature_c": "temperature",
    "pressure": "pressure", "pressure_bar": "pressure", "press": "pressure",
    "vibration": "vibration", "vib": "vibration", "vibration_mm_s": "vibration",
    "speed": "speed", "rpm": "speed", "speed_rpm": "speed",
    "error_code": "error_code", "code": "error_code", "alarm": "error_code",
    "maintenance_event": "maintenance_event", "maintenance": "maintenance_event",
    "level": "level", "severity": "level", "message": "message", "msg": "message",
    "date": "date", "component": "component", "action": "action", "notes": "notes", "technician": "technician",
}

MACHINE_RE = re.compile(r"\b([A-Z]{1,3}-\d{2,4})\b")
TS_RE = re.compile(r"(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)")
CODE_RE = re.compile(r"\b(E\d{3})\b")
LEVEL_RE = re.compile(r"\b(INFO|WARN|WARNING|ERROR|CRITICAL)\b")


def _normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename = {}
    for c in df.columns:
        key = re.sub(r"[^a-z0-9_]", "", str(c).strip().lower().replace(" ", "_"))
        if key in COLUMN_ALIASES:
            rename[c] = COLUMN_ALIASES[key]
    return df.rename(columns=rename)


def read_csv_bytes(content: bytes) -> pd.DataFrame:
    try:
        return pd.read_csv(io.BytesIO(content))
    except Exception as exc:  # pandas raises many types
        raise IngestionError(f"Could not read CSV: {exc}") from exc


def parse_sensor_csv(content: bytes) -> ParseResult:
    """Validate a sensor CSV. Requires machine_id, timestamp and at least one sensor column."""
    df = _normalise_columns(read_csv_bytes(content))
    missing = [c for c in ("machine_id", "timestamp") if c not in df.columns]
    if missing:
        raise IngestionError(f"Missing required column(s): {', '.join(missing)}. Found: {', '.join(map(str, df.columns))}")
    present = [s for s in SENSORS if s in df.columns]
    if not present:
        raise IngestionError(f"No sensor columns found; expected at least one of {SENSORS}")
    warnings = []
    for s in SENSORS:
        if s not in df.columns:
            df[s] = np.nan
            warnings.append(f"Column '{s}' not present: stored as missing (not imputed).")
    n_in = len(df)
    df["machine_id"] = df["machine_id"].astype(str).str.strip()
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    for s in SENSORS:
        before = df[s].notna().sum()
        df[s] = pd.to_numeric(df[s], errors="coerce")
        lost = before - df[s].notna().sum()
        if lost:
            warnings.append(f"{lost} non-numeric '{s}' value(s) stored as missing.")
        lo, hi = PLAUSIBLE_RANGE[s]
        out = ((df[s] < lo) | (df[s] > hi)).sum()
        if out:
            warnings.append(f"{out} '{s}' value(s) outside the plausible range {lo}..{hi}; kept and flagged by evidence extraction.")
    bad = df["timestamp"].isna() | df["machine_id"].isin(["", "nan", "None"]) | df[SENSORS].isna().all(axis=1)
    df = df[~bad].drop_duplicates(subset=["machine_id", "timestamp"], keep="last")

    log_events = maintenance = None
    if "error_code" in df.columns:
        ec = df[df["error_code"].notna() & (df["error_code"].astype(str).str.strip() != "")]
        if len(ec):
            log_events = pd.DataFrame({"machine_id": ec["machine_id"], "timestamp": ec["timestamp"], "level": "WARN",
                                       "error_code": ec["error_code"].astype(str).str.strip().str.upper(),
                                       "message": "Error code recorded in sensor file"})
    if "maintenance_event" in df.columns:
        me = df[df["maintenance_event"].notna() & (df["maintenance_event"].astype(str).str.strip() != "")]
        if len(me):
            maintenance = pd.DataFrame({"machine_id": me["machine_id"], "date": me["timestamp"].dt.normalize(),
                                        "component": "General", "action": me["maintenance_event"].astype(str)})
    frame = df[["machine_id", "timestamp", *SENSORS]].sort_values(["machine_id", "timestamp"]).reset_index(drop=True)
    if frame.empty:
        raise IngestionError("No valid rows after validation (check timestamps and machine IDs).")
    return ParseResult(frame, len(frame), n_in - len(frame), warnings, log_events, maintenance)


def _normalise_level(level: str | None, code: str | None) -> str:
    if level:
        level = level.upper()
        return "WARN" if level == "WARNING" else level
    return "WARN" if code else "INFO"


def parse_log_text(text: str) -> ParseResult:
    """Parse a TXT log. Supports `ts | machine | level | code | message` and free-text lines."""
    records, rejected = [], 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 5:
            ts, mid, level, code, msg = parts[0], parts[1], parts[2], parts[3], " | ".join(parts[4:])
            code = None if code in ("-", "", "None") else code.upper()
        else:
            ts_m, mid_m = TS_RE.search(line), MACHINE_RE.search(line)
            if not ts_m or not mid_m:
                rejected += 1
                continue
            ts, mid = ts_m.group(1), mid_m.group(1)
            code_m, level_m = CODE_RE.search(line), LEVEL_RE.search(line)
            code = code_m.group(1) if code_m else None
            level = level_m.group(1) if level_m else None
            msg = line[ts_m.end():].replace(mid, "", 1).strip(" :-|")
        t = pd.to_datetime(ts, errors="coerce")
        if pd.isna(t) or not MACHINE_RE.fullmatch(mid or ""):
            rejected += 1
            continue
        records.append({"machine_id": mid, "timestamp": t, "level": _normalise_level(level, code),
                        "error_code": code, "message": msg or "(no message)"})
    if not records:
        raise IngestionError("No parseable log lines (need a timestamp and a machine ID such as P-101 on each line).")
    return ParseResult(pd.DataFrame(records), len(records), rejected)


def parse_log_csv(content: bytes) -> ParseResult:
    df = _normalise_columns(read_csv_bytes(content))
    if "message" not in df.columns and "error_code" not in df.columns:
        raise IngestionError("Log CSV needs a 'message' or 'error_code' column.")
    for c in ("machine_id", "timestamp"):
        if c not in df.columns:
            raise IngestionError(f"Log CSV missing required column '{c}'.")
    n_in = len(df)
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df[df["timestamp"].notna() & df["machine_id"].notna()].copy()
    df["machine_id"] = df["machine_id"].astype(str).str.strip()
    df["error_code"] = df.get("error_code", pd.Series([None] * len(df), index=df.index))
    df["error_code"] = df["error_code"].where(df["error_code"].notna(), None)
    df["message"] = df.get("message", pd.Series(["(no message)"] * len(df), index=df.index)).fillna("(no message)")
    df["level"] = [_normalise_level(l if isinstance(l, str) else None, c) for l, c in zip(df.get("level", [None] * len(df)), df["error_code"])]
    out = df[["machine_id", "timestamp", "level", "error_code", "message"]].reset_index(drop=True)
    if out.empty:
        raise IngestionError("No valid log rows.")
    return ParseResult(out, len(out), n_in - len(out))


def parse_maintenance_csv(content: bytes) -> ParseResult:
    df = _normalise_columns(read_csv_bytes(content))
    if "date" not in df.columns and "timestamp" in df.columns:
        df["date"] = df["timestamp"]
    missing = [c for c in ("date", "machine_id", "action") if c not in df.columns]
    if missing:
        raise IngestionError(f"Maintenance CSV missing column(s): {', '.join(missing)}")
    n_in = len(df)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df[df["date"].notna() & df["machine_id"].notna() & df["action"].notna()].copy()
    df["machine_id"] = df["machine_id"].astype(str).str.strip()
    df["component"] = df.get("component", "General")
    df["component"] = df["component"].fillna("General")
    notes = df["notes"] if "notes" in df.columns else df.get("technician", "")
    df["notes"] = notes.fillna("") if isinstance(notes, pd.Series) else notes
    df["category"] = df["action"].astype(str).map(categorize_maintenance)
    out = df[["machine_id", "date", "component", "action", "category", "notes"]].reset_index(drop=True)
    if out.empty:
        raise IngestionError("No valid maintenance rows.")
    return ParseResult(out, len(out), n_in - len(out))


def extract_document_text(filename: str, content: bytes) -> tuple[str, int]:
    """Return (text, page_count). Supports PDF, TXT and MD."""
    name = filename.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(content))
            pages = [p.extract_text() or "" for p in reader.pages]
        except Exception as exc:
            raise IngestionError(f"Could not read PDF: {exc}") from exc
        text = "\n".join(pages)
        if not text.strip():
            raise IngestionError("PDF contains no extractable text (scanned PDFs need OCR, which is not supported).")
        return text, len(pages)
    if name.endswith((".txt", ".md")):
        text = content.decode("utf-8", errors="replace")
        if not text.strip():
            raise IngestionError("Document is empty.")
        return text, 1
    raise IngestionError("Unsupported document type; upload PDF, TXT or MD.")
