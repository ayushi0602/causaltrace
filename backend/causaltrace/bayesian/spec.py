"""Documented priors and likelihoods for the root cause model.

ILLUSTRATIVE NUMBERS. These probabilities were chosen by hand from generic
maintenance-engineering reasoning (e.g. "bearing wear almost always raises
vibration"). They are NOT estimated from real failure data and are NOT
validated industrial probabilities. Human feedback can update the priors;
every change is recorded in the prior_history table.
"""
from __future__ import annotations

CAUSES = ["cooling_failure", "lubrication_deficiency", "bearing_wear", "shaft_misalignment",
          "valve_malfunction", "seal_leakage", "motor_overload", "sensor_fault", "other"]

# P(cause) before any evidence: a rough "how often does this happen" guess.
PRIORS = {
    "cooling_failure": 0.13, "lubrication_deficiency": 0.15, "bearing_wear": 0.17, "shaft_misalignment": 0.10,
    "valve_malfunction": 0.11, "seal_leakage": 0.10, "motor_overload": 0.10, "sensor_fault": 0.08, "other": 0.06,
}
PRIOR_RATIONALE = {
    "cooling_failure": "Common in pumps/compressors with fouling-prone coolant circuits.",
    "lubrication_deficiency": "One of the most frequent causes of rotating-equipment problems in maintenance literature.",
    "bearing_wear": "Most frequent mechanical failure mode of rotating machines; highest prior.",
    "shaft_misalignment": "Frequent after coupling/motor work, less common otherwise.",
    "valve_malfunction": "Typical for pumps with control valves.",
    "seal_leakage": "Typical for pumps and hydraulic circuits.",
    "motor_overload": "Process-driven (jams, high demand); moderately common.",
    "sensor_fault": "Instrumentation faults are common but usually announced by signal-fault codes.",
    "other": "Catch-all for causes the model does not know. Kept non-zero so the model can say 'none of the above'.",
}

# Evidence variables: name -> (group, description)
VARIABLES = {
    "high_temperature": ("sensor", "Temperature well above this machine's baseline"),
    "high_vibration": ("sensor", "Vibration well above baseline"),
    "pressure_fluctuation": ("sensor", "Pressure oscillating (high 1-h rolling std)"),
    "pressure_drop": ("sensor", "Pressure level below baseline"),
    "speed_drop": ("sensor", "Speed below baseline"),
    "speed_fluctuation": ("sensor", "Speed oscillating (high 1-h rolling std)"),
    "implausible_reading": ("sensor", "Out-of-range, missing or stuck sensor values"),
    "code_E101": ("error_code", "E101 over-temperature warning logged"),
    "code_E205": ("error_code", "E205 vibration limit logged"),
    "code_E310": ("error_code", "E310 pressure deviation logged"),
    "code_E330": ("error_code", "E330 low pressure / leak logged"),
    "code_E412": ("error_code", "E412 lubricant flow low logged"),
    "code_E520": ("error_code", "E520 coolant flow low logged"),
    "code_E615": ("error_code", "E615 sensor signal fault logged"),
    "code_E701": ("error_code", "E701 motor overcurrent logged"),
    "lubrication_overdue": ("maintenance", "Last lubrication more than 35 days before the incident"),
    "cooling_service_overdue": ("maintenance", "Last cooling service more than 75 days before the incident"),
    "recent_valve_seal_work": ("maintenance", "Valve or seal work within 14 days before the incident"),
    "bearing_age_high": ("maintenance", "Last bearing replacement more than 365 days before the incident"),
}

_C = CAUSES


def _row(values: dict[str, float], default: float) -> dict[str, float]:
    return {c: values.get(c, default) for c in _C}


# P(variable = True | cause). Order of keys in each row follows CAUSES.
LIKELIHOODS: dict[str, dict[str, float]] = {
    "high_temperature": _row({"cooling_failure": .95, "lubrication_deficiency": .80, "bearing_wear": .25, "shaft_misalignment": .15,
                              "valve_malfunction": .05, "seal_leakage": .10, "motor_overload": .85, "sensor_fault": .60, "other": .30}, .1),
    "high_vibration": _row({"cooling_failure": .05, "lubrication_deficiency": .75, "bearing_wear": .95, "shaft_misalignment": .90,
                            "valve_malfunction": .10, "seal_leakage": .05, "motor_overload": .25, "sensor_fault": .03, "other": .30}, .1),
    "pressure_fluctuation": _row({"valve_malfunction": .90, "seal_leakage": .60, "bearing_wear": .08, "shaft_misalignment": .10,
                                  "motor_overload": .08, "other": .20}, .05),
    "pressure_drop": _row({"valve_malfunction": .15, "seal_leakage": .85, "cooling_failure": .05, "motor_overload": .05,
                           "other": .15}, .03),
    "speed_drop": _row({"motor_overload": .90, "lubrication_deficiency": .10, "bearing_wear": .08, "shaft_misalignment": .05,
                        "valve_malfunction": .05, "seal_leakage": .05, "other": .15}, .03),
    "speed_fluctuation": _row({"shaft_misalignment": .70, "motor_overload": .25, "bearing_wear": .15, "lubrication_deficiency": .10,
                               "other": .15}, .05),
    "implausible_reading": _row({"sensor_fault": .90, "other": .05}, .02),
    "code_E101": _row({"cooling_failure": .85, "lubrication_deficiency": .60, "motor_overload": .70, "sensor_fault": .40,
                       "bearing_wear": .10, "shaft_misalignment": .05, "seal_leakage": .05, "other": .15}, .03),
    "code_E205": _row({"bearing_wear": .85, "shaft_misalignment": .75, "lubrication_deficiency": .40, "motor_overload": .10,
                       "valve_malfunction": .05, "other": .15}, .03),
    "code_E310": _row({"valve_malfunction": .85, "seal_leakage": .55, "bearing_wear": .05, "shaft_misalignment": .05,
                       "motor_overload": .05, "sensor_fault": .05, "other": .10}, .03),
    "code_E330": _row({"seal_leakage": .75, "valve_malfunction": .10, "other": .05}, .02),
    "code_E412": _row({"lubrication_deficiency": .70, "bearing_wear": .08, "motor_overload": .05, "other": .05}, .03),
    "code_E520": _row({"cooling_failure": .70, "lubrication_deficiency": .05, "other": .05}, .03),
    "code_E615": _row({"sensor_fault": .80, "other": .05}, .03),
    "code_E701": _row({"motor_overload": .80, "lubrication_deficiency": .05, "bearing_wear": .05, "shaft_misalignment": .05,
                       "other": .05}, .03),
    "lubrication_overdue": _row({"lubrication_deficiency": .65, "bearing_wear": .15, "other": .12}, .10),
    "cooling_service_overdue": _row({"cooling_failure": .60, "other": .12}, .10),
    "recent_valve_seal_work": _row({"valve_malfunction": .45, "seal_leakage": .40, "other": .10}, .08),
    "bearing_age_high": _row({"bearing_wear": .55, "shaft_misalignment": .25, "lubrication_deficiency": .25, "other": .20}, .20),
}

LIKELIHOOD_RATIONALE = (
    "Each number is P(observation | cause). High values (0.8-0.95) mean the cause almost always produces the "
    "observation (e.g. bearing wear -> vibration). Low values (0.02-0.1) are a small 'leak' so no single "
    "observation can make a cause impossible. Values were set by hand for this demo and are not validated."
)
