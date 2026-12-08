# Diagnostic report: incident #7

Investigation #7 · generated 2026-12-08T15:19:46+00:00 · Extractive / rule-based explanation mode (no LLM configured)

> Probabilities come from a hand-specified Bayesian model with illustrative numbers. They are not validated industrial failure probabilities. All causes are hypotheses until confirmed by an engineer.

## Incident summary
- **Machine:** P-101 Centrifugal Pump A (centrifugal_pump, Cooling water loop, Bay 1)
- **Window:** 2026-11-08 07:10:00 → 2026-11-08 13:00:00 · severity **high**
- **Anomalies:** 24 of 36 readings; top parameters: temperature, speed, vibration
- **Symptoms observed:** High temperature
- **Affected components (hypothesised):** Cooling system

## Ranked root causes (model output, unconfirmed)

| # | Cause | Prior | Posterior |
|---|---|---|---|
| 1 | Cooling system failure | 0.130 | >0.999 |
| 2 | Insufficient lubrication | 0.150 | <0.001 |
| 3 | Other / unmodelled cause | 0.060 | <0.001 |
| 4 | Motor overload | 0.100 | <0.001 |
| 5 | Sensor fault | 0.080 | <0.001 |

### Cooling system failure (posterior >0.999): Unconfirmed: requires human review
- supports: Temperature well above this machine's baseline: median robust z of temperature = +11.0 (threshold +3)
- supports: NOT: Vibration well above baseline: median robust z of vibration = +0.7 (threshold +3)
- supports: E101 over-temperature warning logged: E101 (Over-temperature warning) logged 2x in window
- supports: NOT: E205 vibration limit logged: E205 not logged in window
- supports: E520 coolant flow low logged: E520 (Coolant flow low) logged 3x in window
- supports: Last cooling service more than 75 days before the incident: Last cooling service 96 days before incident (threshold 75)
- graph path: High temperature → Overheating → Cooling system failure
- graph path: E101 Over-temperature warning → High temperature → Overheating → Cooling system failure
- graph path: E520 Coolant flow low → Cooling system failure

### Insufficient lubrication (posterior <0.001): Unconfirmed: requires human review
- supports: Temperature well above this machine's baseline: median robust z of temperature = +11.0 (threshold +3)
- supports: E101 over-temperature warning logged: E101 (Over-temperature warning) logged 2x in window
- against: NOT: Vibration well above baseline: median robust z of vibration = +0.7 (threshold +3)
- against: NOT: E412 lubricant flow low logged: E412 not logged in window
- against: E520 coolant flow low logged: E520 (Coolant flow low) logged 3x in window
- against: NOT: Last lubrication more than 35 days before the incident: Last lubrication 11 days before incident (threshold 35)
- against: Last cooling service more than 75 days before the incident: Last cooling service 96 days before incident (threshold 75)
- graph path: High temperature → Overheating → Insufficient lubrication
- graph path: High temperature → Mechanical degradation → Insufficient lubrication
- graph path: E101 Over-temperature warning → High temperature → Overheating → Insufficient lubrication

### Other / unmodelled cause (posterior <0.001): Unconfirmed: requires human review
- against: Temperature well above this machine's baseline: median robust z of temperature = +11.0 (threshold +3)
- against: E101 over-temperature warning logged: E101 (Over-temperature warning) logged 2x in window
- against: E520 coolant flow low logged: E520 (Coolant flow low) logged 3x in window

## Relevant logs (verbatim)
- `2026-11-08 09:00:00` ERROR E520: Coolant flow below threshold
- `2026-11-08 10:00:00` WARN E101: Over-temperature warning: casing temperature above alarm limit
- `2026-11-08 11:08:00` ERROR E520: Coolant flow below threshold
- `2026-11-08 11:44:00` WARN E101: Over-temperature warning: casing temperature above alarm limit
- `2026-11-08 13:01:00` ERROR E520: Coolant flow below threshold

## Retrieved document evidence (verbatim passages)
- **Controller_Error_Code_Reference.pdf** (relevance 0.67; mentions: Cooling system failure, Insufficient lubrication, Seal leakage, Motor overload, Sensor fault): "Possible causes: seal leakage, gasket failure.
E412 Lubricant flow low
Possible causes: insufficient lubrication, blocked lubricant line, empty grease reservoir.
E520 Coolant flow low
Possible causes: cooling system failure, clogged coolant strainer, fan fault.
E615 Sensor signal fault
Signal out of…"
- **Controller_Error_Code_Reference.pdf** (relevance 0.63; mentions: Cooling system failure, Insufficient lubrication, Bearing wear, Shaft misalignment, Valve malfunction, Seal leakage, Motor overload): "Plant Controller Error Code Reference
SYNTHETIC DOCUMENT - written for the CausalTrace demo. Not a real manufacturer's manual; values and procedures are illustrative.
E101 Over-temperature warning
Temperature above alarm limit. Possible causes: cooling failure, insufficient lubrication, motor overlo…"
- **Centrifugal_Pump_OM_Manual.pdf** (relevance 0.63; mentions: Cooling system failure): "Centrifugal Pump P-100 Series - Operation and Maintenance Manual
SYNTHETIC DOCUMENT - written for the CausalTrace demo. Not a real manufacturer's manual; values and procedures are illustrative.
1. Normal operating ranges
Casing temperature 58-66 C. Discharge pressure 5.8-6.2 bar. Overall vibration v…"
- **Centrifugal_Pump_OM_Manual.pdf** (relevance 0.57; mentions: Cooling system failure, Insufficient lubrication, Bearing wear): "first: a clogged coolant strainer or fouled heat exchanger reduces heat removal and the controller raises E520 (coolant
flow low) followed by E101 (over-temperature). Clean the strainer, flush the heat exchanger and verify the cooling fan. If
temperature rises together with vibration, suspect insuff…"
- **Screw_Air_Compressor_Service_Manual.pdf** (relevance 0.53; mentions: Cooling system failure, Insufficient lubrication, Bearing wear): "E205 when the vibration limit is exceeded. Action: perform vibration analysis, inspect the bearing for spalling and
replace the bearing assembly if defects are found. Bearing wear is more likely when the last bearing replacement was
more than 12 months ago.
3. Lubrication and oil system
Low oil flow…"

## Recommended inspection / maintenance actions (rule-based, generated)
- Inspect cooling circuit: coolant flow, fan, strainer (Cooling system failure; first)
- Clean heat exchanger / coolant filter (Cooling system failure; first)

## Explanation (generated from templates)
Between 2026-11-08 07:10:00 and 2026-11-08 13:00:00, P-101 (Centrifugal Pump A) showed high temperature; logs contained E101, E520. The Bayesian model ranks 'Cooling system failure' highest (posterior >0.999, prior 0.13; strongly supported hypothesis (not confirmed)). The most influential observation was 'E520 coolant flow low logged' (present; likelihood ratio 10^+1.30). Runner-up: 'Insufficient lubrication' (<0.001).

## Missing information
- none

## Uncertainty
- Confidence: strongly supported hypothesis (not confirmed) (top posterior >0.999, margin >0.999)
- Assumption: Single root cause per incident
- Assumption: Observations conditionally independent given the cause
- Assumption: Missing evidence is excluded, not imputed
- Assumption: Probabilities are illustrative, not validated industrial probabilities

## Human review
- Verdict: **confirmed** · actual cause: cooling_failure · action: Cleaned coolant strainer and flushed heat exchanger · notes: Coolant strainer found clogged (demo review, scripted)
