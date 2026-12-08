"""Domain knowledge used to build the knowledge graph and label evidence.

Everything here is hand-written, illustrative engineering knowledge for the
synthetic demo plant. It is NOT taken from a real manufacturer's manual.
"""
from __future__ import annotations

SENSORS = ["temperature", "pressure", "vibration", "speed"]
SENSOR_UNITS = {"temperature": "°C", "pressure": "bar", "vibration": "mm/s", "speed": "rpm"}

# Machine types -> components. Each component lists the sensors mounted on it.
MACHINE_TYPES: dict[str, dict[str, list[str]]] = {
    "centrifugal_pump": {
        "Drive motor": ["speed"],
        "Bearing assembly": ["vibration"],
        "Cooling system": ["temperature"],
        "Discharge valve": ["pressure"],
        "Mechanical seal": [],
        "Shaft coupling": [],
        "Lubrication system": [],
    },
    "air_compressor": {
        "Drive motor": ["speed"],
        "Bearing assembly": ["vibration"],
        "Cooling system": ["temperature"],
        "Discharge valve": ["pressure"],
        "Shaft coupling": [],
        "Lubrication system": [],
    },
    "conveyor_motor": {
        "Drive motor": ["speed", "temperature"],
        "Bearing assembly": ["vibration"],
        "Gearbox": ["pressure"],
        "Shaft coupling": [],
        "Lubrication system": [],
        "Cooling system": [],
    },
    "hydraulic_press": {
        "Hydraulic pump motor": ["speed"],
        "Bearing assembly": ["vibration"],
        "Hydraulic circuit": ["pressure", "temperature"],
        "Mechanical seal": [],
        "Discharge valve": [],
        "Cooling system": [],
    },
    # Used for machines that appear in uploaded data but are not in the registry.
    "generic": {
        "Drive motor": ["speed"],
        "Bearing assembly": ["vibration"],
        "Cooling system": ["temperature"],
        "Pressure circuit": ["pressure"],
        "Lubrication system": [],
    },
}

# Sample plant (synthetic).
MACHINES = [
    {"machine_id": "P-101", "name": "Centrifugal Pump A", "machine_type": "centrifugal_pump", "location": "Cooling water loop, Bay 1"},
    {"machine_id": "P-102", "name": "Centrifugal Pump B", "machine_type": "centrifugal_pump", "location": "Process water loop, Bay 1"},
    {"machine_id": "C-201", "name": "Screw Air Compressor", "machine_type": "air_compressor", "location": "Utility room"},
    {"machine_id": "M-301", "name": "Conveyor Drive Motor", "machine_type": "conveyor_motor", "location": "Packing line 3"},
    {"machine_id": "H-401", "name": "Hydraulic Press", "machine_type": "hydraulic_press", "location": "Forming cell 4"},
]

# Normal operating baselines per machine type (mean, std) used by the generator
# and as nominal ranges in the UI.
BASELINES = {
    "centrifugal_pump": {"temperature": (62.0, 1.5), "pressure": (6.0, 0.12), "vibration": (2.2, 0.25), "speed": (1480.0, 8.0)},
    "air_compressor": {"temperature": (78.0, 2.0), "pressure": (7.5, 0.10), "vibration": (3.0, 0.30), "speed": (2950.0, 12.0)},
    "conveyor_motor": {"temperature": (55.0, 1.5), "pressure": (2.0, 0.05), "vibration": (1.8, 0.20), "speed": (1450.0, 6.0)},
    "hydraulic_press": {"temperature": (48.0, 1.2), "pressure": (160.0, 2.0), "vibration": (2.5, 0.25), "speed": (1200.0, 8.0)},
}
# Physically plausible ranges; readings outside these count as implausible.
PLAUSIBLE_RANGE = {"temperature": (-20.0, 150.0), "pressure": (0.0, 400.0), "vibration": (0.0, 50.0), "speed": (0.0, 5000.0)}

SYMPTOMS = {
    "high_temperature": "High temperature",
    "high_vibration": "Excessive vibration",
    "pressure_fluctuation": "Pressure fluctuation",
    "pressure_drop": "Pressure drop",
    "speed_drop": "Speed drop",
    "speed_fluctuation": "Speed oscillation",
    "implausible_reading": "Implausible / stuck sensor reading",
}
SYMPTOM_SENSOR = {
    "high_temperature": "temperature", "high_vibration": "vibration",
    "pressure_fluctuation": "pressure", "pressure_drop": "pressure",
    "speed_drop": "speed", "speed_fluctuation": "speed", "implausible_reading": "temperature",
}

FAILURES = {
    "overheating": {"label": "Overheating", "symptoms": ["high_temperature"]},
    "mechanical_degradation": {"label": "Mechanical degradation", "symptoms": ["high_vibration", "high_temperature", "speed_fluctuation"]},
    "pressure_instability": {"label": "Pressure instability", "symptoms": ["pressure_fluctuation", "pressure_drop"]},
    "drive_overload": {"label": "Drive overload", "symptoms": ["speed_drop", "high_temperature"]},
    "instrumentation_fault": {"label": "Instrumentation fault", "symptoms": ["implausible_reading"]},
}

ROOT_CAUSES: dict[str, dict] = {
    "cooling_failure": {
        "label": "Cooling system failure", "failures": ["overheating"], "component": "Cooling system",
        "keywords": ["cooling", "coolant", "heat exchanger", "fan", "radiator"],
        "actions": ["inspect_cooling", "clean_heat_exchanger"],
    },
    "lubrication_deficiency": {
        "label": "Insufficient lubrication", "failures": ["overheating", "mechanical_degradation"], "component": "Lubrication system",
        "keywords": ["lubrication", "lubricant", "grease", "oil level", "oil flow"],
        "actions": ["relubricate", "inspect_bearings"],
    },
    "bearing_wear": {
        "label": "Bearing wear", "failures": ["mechanical_degradation"], "component": "Bearing assembly",
        "keywords": ["bearing wear", "bearing", "spalling", "race defect"],
        "actions": ["inspect_bearings", "replace_bearing"],
    },
    "shaft_misalignment": {
        "label": "Shaft misalignment", "failures": ["mechanical_degradation"], "component": "Shaft coupling",
        "keywords": ["misalignment", "coupling", "alignment"],
        "actions": ["laser_alignment"],
    },
    "valve_malfunction": {
        "label": "Valve malfunction", "failures": ["pressure_instability"], "component": "Discharge valve",
        "keywords": ["valve", "actuator", "valve sticking", "hunting"],
        "actions": ["inspect_valve", "recalibrate_valve"],
    },
    "seal_leakage": {
        "label": "Seal leakage", "failures": ["pressure_instability"], "component": "Mechanical seal",
        "keywords": ["seal", "leak", "leakage", "gasket"],
        "actions": ["replace_seal", "leak_test"],
    },
    "motor_overload": {
        "label": "Motor overload", "failures": ["drive_overload", "overheating"], "component": "Drive motor",
        "keywords": ["overload", "overcurrent", "motor current", "jam"],
        "actions": ["check_load", "inspect_motor"],
    },
    "sensor_fault": {
        "label": "Sensor fault", "failures": ["instrumentation_fault"], "component": "Instrumentation",
        "keywords": ["sensor fault", "calibration", "signal fault", "wiring", "transmitter"],
        "actions": ["check_sensor", "recalibrate_sensor"],
    },
}

MAINTENANCE_ACTIONS = {
    "inspect_cooling": "Inspect cooling circuit: coolant flow, fan, strainer",
    "clean_heat_exchanger": "Clean heat exchanger / coolant filter",
    "relubricate": "Re-lubricate bearings and check lubricant level",
    "inspect_bearings": "Vibration spectrum check and bearing inspection",
    "replace_bearing": "Replace bearing assembly",
    "laser_alignment": "Laser shaft alignment of motor-to-load coupling",
    "inspect_valve": "Stroke-test and inspect discharge valve and actuator",
    "recalibrate_valve": "Recalibrate valve positioner",
    "replace_seal": "Replace mechanical seal",
    "leak_test": "Pressure leak test of the circuit",
    "check_load": "Check driven load for jams or excessive demand",
    "inspect_motor": "Measure motor current and insulation; inspect motor",
    "check_sensor": "Check sensor wiring and connector",
    "recalibrate_sensor": "Recalibrate or replace sensor / transmitter",
}

ERROR_CODES = {
    "E101": {"description": "Over-temperature warning", "symptom": "high_temperature", "indicates": []},
    "E205": {"description": "Vibration limit exceeded", "symptom": "high_vibration", "indicates": []},
    "E310": {"description": "Discharge pressure deviation", "symptom": "pressure_fluctuation", "indicates": ["valve_malfunction", "seal_leakage"]},
    "E330": {"description": "Low pressure / leak suspected", "symptom": "pressure_drop", "indicates": ["seal_leakage"]},
    "E412": {"description": "Lubricant flow low", "symptom": None, "indicates": ["lubrication_deficiency"]},
    "E520": {"description": "Coolant flow low", "symptom": None, "indicates": ["cooling_failure"]},
    "E615": {"description": "Sensor signal fault", "symptom": "implausible_reading", "indicates": ["sensor_fault"]},
    "E701": {"description": "Motor overcurrent", "symptom": "speed_drop", "indicates": ["motor_overload"]},
}

# Maintenance log action categories (normalised from free-text actions).
MAINTENANCE_CATEGORIES = {
    "lubrication": ["lubricat", "grease", "oil top", "oil change"],
    "cooling_service": ["coolant", "cooling", "heat exchanger", "fan clean", "radiator"],
    "valve_work": ["valve", "actuator", "positioner"],
    "seal_work": ["seal", "gasket"],
    "bearing_replacement": ["bearing replace", "replaced bearing", "new bearing"],
    "alignment": ["alignment", "align"],
    "sensor_calibration": ["calibrat", "sensor"],
    "inspection": ["inspect", "check", "routine"],
}


def cause_label(cause: str) -> str:
    if cause == "other":
        return "Other / unmodelled cause"
    return ROOT_CAUSES.get(cause, {}).get("label", cause)


def components_for(machine_type: str) -> list[str]:
    return list(MACHINE_TYPES.get(machine_type, {}).keys())


def causes_mentioned(text: str) -> list[str]:
    """Root causes whose keywords appear in a text passage (simple keyword match)."""
    low = text.lower()
    return [c for c, info in ROOT_CAUSES.items() if any(k in low for k in info["keywords"])]


def categorize_maintenance(action_text: str) -> str:
    low = action_text.lower()
    for cat, keys in MAINTENANCE_CATEGORIES.items():
        if any(k in low for k in keys):
            return cat
    return "other"
