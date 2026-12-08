"""SYNTHETIC technical documents for the demo plant (manuals, reports, references).

These texts were written for CausalTrace. They are not real manufacturer manuals;
the advice is generic, textbook-level maintenance guidance.
"""
from __future__ import annotations

from pathlib import Path

DISCLAIMER = ("SYNTHETIC DOCUMENT - written for the CausalTrace demo. Not a real manufacturer's manual; "
              "values and procedures are illustrative.")

DOCUMENTS: list[dict] = [
    {
        "name": "Centrifugal_Pump_OM_Manual.pdf", "doc_type": "manual", "format": "pdf",
        "title": "Centrifugal Pump P-100 Series - Operation and Maintenance Manual",
        "sections": [
            ("1. Normal operating ranges",
             "Casing temperature 58-66 C. Discharge pressure 5.8-6.2 bar. Overall vibration velocity below 3.0 mm/s. "
             "Shaft speed 1470-1490 rpm. Readings outside these bands for more than 30 minutes should be investigated."),
            ("2. Troubleshooting: high casing temperature",
             "A steady rise in casing temperature with normal vibration usually points to a cooling problem. Check the "
             "coolant flow first: a clogged coolant strainer or fouled heat exchanger reduces heat removal and the "
             "controller raises E520 (coolant flow low) followed by E101 (over-temperature). Clean the strainer, flush the "
             "heat exchanger and verify the cooling fan. If temperature rises together with vibration, suspect "
             "insufficient lubrication of the bearings instead: degraded grease increases friction and heat."),
            ("3. Troubleshooting: excessive vibration",
             "Rising vibration with occasional spikes is typical of bearing wear (race defects, spalling). Confirm with a "
             "vibration spectrum and inspect the bearing. Vibration that appears together with small speed oscillation "
             "often indicates shaft misalignment at the coupling; perform a laser alignment. Bearings older than one year "
             "of continuous duty are more likely to show wear."),
            ("4. Troubleshooting: pressure fluctuation",
             "Periodic oscillation of discharge pressure (hunting) is usually caused by a discharge valve malfunction: a "
             "sticking valve stem or a badly tuned valve positioner. Faults often appear shortly after valve or actuator "
             "work. Stroke-test the valve and recalibrate the positioner. A gradual pressure drop is more consistent with "
             "seal leakage; inspect the mechanical seal and perform a leak test."),
            ("5. Preventive maintenance intervals",
             "Lubrication: every 3 weeks. Cooling service (coolant filter, fan): every 2 months. Sensor calibration: every "
             "4 months. Vibration survey: monthly. Bearing replacement: inspect annually."),
        ],
    },
    {
        "name": "Screw_Air_Compressor_Service_Manual.pdf", "doc_type": "manual", "format": "pdf",
        "title": "Screw Air Compressor C-200 - Service Manual",
        "sections": [
            ("1. Operating envelope",
             "Discharge temperature 74-82 C, discharge pressure 7.3-7.7 bar, vibration below 4.0 mm/s, speed 2930-2970 rpm."),
            ("2. Bearing condition",
             "The rotor bearings are the most common source of increased vibration. A worn bearing produces a gradual "
             "vibration increase with intermittent spikes and sometimes an audible grinding noise near the drive end. "
             "The controller reports E205 when the vibration limit is exceeded. Action: perform vibration analysis, "
             "inspect the bearing for spalling and replace the bearing assembly if defects are found. Bearing wear is "
             "more likely when the last bearing replacement was more than 12 months ago."),
            ("3. Lubrication and oil system",
             "Low oil flow (E412) or overdue lubrication raises both temperature and vibration. Check oil level and oil "
             "filter, then re-lubricate."),
            ("4. Cooling",
             "An oil cooler or fan fault raises discharge temperature without affecting vibration. E520 indicates low "
             "coolant flow. Clean the cooler fins and check the fan motor."),
        ],
    },
    {
        "name": "Conveyor_Drive_Motor_Manual.pdf", "doc_type": "manual", "format": "pdf",
        "title": "Conveyor Drive Motor M-300 - Maintenance Guide",
        "sections": [
            ("1. Overview", "Induction motor driving packing-line conveyors through a gearbox. Nominal speed 1450 rpm."),
            ("2. Motor overload",
             "When the conveyor is jammed or overloaded the motor draws excess current (E701 motor overcurrent), speed "
             "drops by several percent and winding temperature rises. Check the driven load for jams, measure motor "
             "current and inspect the motor. Repeated overload shortens insulation life."),
            ("3. Lubrication",
             "Motor and gearbox bearings must be greased every three weeks. Insufficient lubrication shows as rising "
             "temperature together with rising vibration; E412 reports low lubricant flow. Dark or hardened grease "
             "confirms degraded lubrication. Re-lubricate and then check bearings for damage."),
            ("4. Alignment",
             "Misalignment between motor and gearbox coupling causes vibration at running speed and small speed "
             "oscillations. Use laser alignment after any coupling work."),
        ],
    },
    {
        "name": "Hydraulic_Press_Maintenance_Guide.pdf", "doc_type": "manual", "format": "pdf",
        "title": "Hydraulic Press H-400 - Maintenance Guide",
        "sections": [
            ("1. Hydraulic circuit", "Working pressure 155-165 bar; oil temperature 45-52 C."),
            ("2. Pressure drop and leakage",
             "A gradual loss of circuit pressure, often with small pressure fluctuations, is the typical sign of seal "
             "leakage at the cylinder rod seal or a gasket. The controller raises E330 (low pressure / leak suspected) "
             "and may also raise E310. Inspect seals for wear, replace the seal and perform a pressure leak test."),
            ("3. Valve faults",
             "A sticking directional or relief valve produces pressure hunting (periodic oscillation) rather than a "
             "steady drop. Inspect the valve spool and actuator; recalibrate the valve positioner."),
            ("4. Oil overheating",
             "High oil temperature indicates a cooling problem (cooler fouling, low coolant flow, E520)."),
        ],
    },
    {
        "name": "Controller_Error_Code_Reference.pdf", "doc_type": "reference", "format": "pdf",
        "title": "Plant Controller Error Code Reference",
        "sections": [
            ("E101 Over-temperature warning", "Temperature above alarm limit. Possible causes: cooling failure, insufficient lubrication, motor overload."),
            ("E205 Vibration limit exceeded", "Possible causes: bearing wear, shaft misalignment, insufficient lubrication."),
            ("E310 Discharge pressure deviation", "Possible causes: valve malfunction (hunting, sticking), seal leakage."),
            ("E330 Low pressure / leak suspected", "Possible causes: seal leakage, gasket failure."),
            ("E412 Lubricant flow low", "Possible causes: insufficient lubrication, blocked lubricant line, empty grease reservoir."),
            ("E520 Coolant flow low", "Possible causes: cooling system failure, clogged coolant strainer, fan fault."),
            ("E615 Sensor signal fault", "Signal out of range or lost. Possible causes: sensor fault, loose wiring, transmitter calibration error. Process may be normal."),
            ("E701 Motor overcurrent", "Possible causes: motor overload from jammed or excessive load, motor winding fault."),
        ],
    },
    {
        "name": "MR-2026-031_P-102_valve_hunting.pdf", "doc_type": "maintenance_report", "format": "pdf",
        "title": "Maintenance Report MR-2026-031 - P-102 discharge pressure hunting (May 2026)",
        "sections": [
            ("Symptom", "Discharge pressure oscillated by about +/-0.6 bar every 30-40 minutes. Controller raised E310 repeatedly."),
            ("Findings", "Valve positioner feedback linkage was loose after an actuator overhaul two weeks earlier, causing the valve to hunt."),
            ("Action taken", "Tightened linkage, recalibrated the valve positioner and stroke-tested the discharge valve. Pressure stable afterwards."),
            ("Lesson", "Check valve and actuator work first when pressure fluctuation follows recent valve maintenance."),
        ],
    },
    {
        "name": "MR-2025-044_C-201_bearing_failure.txt", "doc_type": "maintenance_report", "format": "txt",
        "title": "Maintenance Report MR-2025-044 - C-201 rotor bearing failure (Sept 2025)",
        "sections": [
            ("Symptom", "Vibration rose from 3 mm/s to above 8 mm/s over two days with spikes; E205 alarms; operators heard grinding."),
            ("Findings", "Outer race spalling on the drive-end bearing. Bearing wear was the root cause."),
            ("Action taken", "Replaced the bearing assembly; vibration returned to baseline."),
        ],
    },
    {
        "name": "MR-2026-052_M-301_overheating.txt", "doc_type": "maintenance_report", "format": "txt",
        "title": "Maintenance Report MR-2026-052 - M-301 overheating (Feb 2026)",
        "sections": [
            ("Symptom", "Motor temperature rose about 10 C and vibration doubled; E412 lubricant flow low."),
            ("Findings", "Lubrication had been skipped for seven weeks; grease was dark and hardened. Insufficient lubrication confirmed."),
            ("Action taken", "Re-greased bearings, replaced grease line; added lubrication task to weekly checklist."),
        ],
    },
    {
        "name": "Sensor_Calibration_Procedure.txt", "doc_type": "procedure", "format": "txt",
        "title": "Instrumentation: Sensor Calibration and Signal Fault Procedure",
        "sections": [
            ("When to suspect a sensor fault",
             "Readings that jump to physically implausible values, drop out, or stay stuck while other sensors on the same "
             "machine are normal usually indicate a sensor fault rather than a process fault. The controller reports E615 "
             "(sensor signal fault)."),
            ("Procedure", "Check sensor wiring and connector, compare with a portable reference instrument, recalibrate or "
             "replace the sensor or transmitter. Do not shut down the process based only on a single faulty signal."),
        ],
    },
]


def document_text(doc: dict) -> str:
    parts = [doc["title"], DISCLAIMER, ""]
    for head, body in doc["sections"]:
        parts += [head, body, ""]
    return "\n".join(parts)


def _ascii(s: str) -> str:
    return s.encode("latin-1", "replace").decode("latin-1")


def write_documents(out_dir: Path) -> list[Path]:
    from fpdf import FPDF  # only needed when generating sample data

    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for doc in DOCUMENTS:
        path = out_dir / doc["name"]
        if doc["format"] == "txt":
            path.write_text(document_text(doc))
        else:
            pdf = FPDF()
            pdf.set_auto_page_break(True, margin=15)
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 14)
            pdf.multi_cell(0, 8, _ascii(doc["title"]), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "I", 8)
            pdf.multi_cell(0, 5, _ascii(DISCLAIMER), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
            for head, body in doc["sections"]:
                pdf.set_font("Helvetica", "B", 11)
                pdf.multi_cell(0, 7, _ascii(head), new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("Helvetica", "", 10)
                pdf.multi_cell(0, 5.5, _ascii(body), new_x="LMARGIN", new_y="NEXT")
                pdf.ln(2)
            pdf.output(str(path))
        paths.append(path)
    return paths
