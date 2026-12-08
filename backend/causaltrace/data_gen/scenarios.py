"""Synthetic failure scenarios injected into the sample dataset.

Each scenario has a ground-truth root cause. These labels exist only because we
generated the data ourselves; they are used for evaluation, never by the model.
"""
from __future__ import annotations

DATA_START = "2026-11-01 00:00:00"
DATA_DAYS = 30
FREQ_MINUTES = 10

SCENARIOS = [
    {
        "id": "S1", "machine_id": "P-101", "cause": "cooling_failure",
        "title": "High temperature on Centrifugal Pump A",
        "start": "2026-11-08 06:00:00", "hours": 10, "severity": 1.0,
        "codes": ["E520", "E101"],
        "maintenance": {"cooling_service_days_ago": 96},
        "story": "Coolant strainer gradually clogged; casing temperature climbed ~18 °C.",
        "fix": ("Cooling system", "Cleaned clogged coolant strainer and flushed heat exchanger"),
    },
    {
        "id": "S2", "machine_id": "C-201", "cause": "bearing_wear",
        "title": "Increased vibration on Screw Air Compressor",
        "start": "2026-11-13 09:00:00", "hours": 14, "severity": 1.0,
        "codes": ["E205"],
        "maintenance": {"bearing_days_ago": 420},
        "story": "Outer-race bearing defect; vibration rose to ~2.8x baseline with spikes.",
        "fix": ("Bearing assembly", "Replaced bearing (new bearing installed), outer race spalling found"),
    },
    {
        "id": "S3", "machine_id": "P-102", "cause": "valve_malfunction",
        "title": "Pressure fluctuation on Centrifugal Pump B",
        "start": "2026-11-17 13:00:00", "hours": 8, "severity": 1.0,
        "codes": ["E310"],
        "maintenance": {"valve_work_days_ago": 6},
        "story": "Discharge valve positioner hunting after recent valve work.",
        "fix": ("Discharge valve", "Recalibrated valve positioner and stroke-tested actuator"),
    },
    {
        "id": "S4", "machine_id": "M-301", "cause": "lubrication_deficiency",
        "title": "Rising temperature and vibration on Conveyor Drive Motor",
        "start": "2026-11-21 04:00:00", "hours": 12, "severity": 1.0,
        "codes": ["E412", "E101"],
        "maintenance": {"lubrication_days_ago": 45},
        "story": "Bearing grease degraded; lubrication overdue.",
        "fix": ("Lubrication system", "Re-greased motor bearings and topped up oil"),
    },
    {
        "id": "S5", "machine_id": "H-401", "cause": "seal_leakage",
        "title": "Pressure drop on Hydraulic Press",
        "start": "2026-11-24 10:00:00", "hours": 9, "severity": 1.0,
        "codes": ["E330", "E310"],
        "maintenance": {},
        "story": "Rod seal leaking; circuit pressure dropped ~12 % with mild fluctuation.",
        "fix": ("Mechanical seal", "Replaced rod seal and performed leak test"),
    },
    {
        "id": "S6", "machine_id": "P-101", "cause": "sensor_fault",
        "title": "Erratic temperature readings on Centrifugal Pump A",
        "start": "2026-11-26 15:00:00", "hours": 5, "severity": 1.0,
        "codes": ["E615"],
        "maintenance": {},
        "story": "Loose temperature transmitter connector: spikes and dropouts, other sensors normal.",
        "fix": ("Instrumentation", "Re-terminated temperature sensor wiring and recalibrated transmitter"),
    },
    {
        "id": "S7", "machine_id": "M-301", "cause": "motor_overload",
        "title": "Speed drop and heating on Conveyor Drive Motor",
        "start": "2026-11-05 11:00:00", "hours": 6, "severity": 1.0,
        "codes": ["E701", "E101"],
        "maintenance": {},
        "story": "Product jam increased conveyor load; motor slowed and heated.",
        "fix": ("Drive motor", "Cleared conveyor jam and checked motor current"),
    },
]
