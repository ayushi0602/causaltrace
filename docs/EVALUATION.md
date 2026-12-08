# Evaluation methodology and results

Reproduce everything with:

```bash
cd backend && python -m scripts.evaluate
```

The run took 48 s on a laptop CPU. It works in a temporary directory, so it never touches the app's database. The results are written to [evaluation_results.json](evaluation_results.json); every number on this page is copied from that file.

> **All data is synthetic.** The fault generator (`data_gen/`) and the Bayesian likelihoods (`bayesian/spec.py`) were written by the same author. The ranking results therefore show that the pipeline is *internally consistent*. They do **not** show that it is accurate on real machines.

## 1. Anomaly detection

**Ground truth:** `sensor_labels.csv` marks every reading inside an injected fault (`is_injected_anomaly`).

**Metrics:**
- *Pointwise* precision, recall and F1 over all readings of all 5 machines.
- *Scenario detection:* a scenario counts as detected when at least one episode overlaps it.
- *False episodes:* episodes that overlap no injected fault. These would become false incidents in the app.

**Data:**
- Seed 7 is the bundled sample. The detector settings were tuned on it, so its numbers are optimistic.
- Seeds 101–105 are five freshly generated datasets that were never looked at while tuning.

| Data | Precision | Recall | F1 | Scenarios | False episodes |
|---|---|---|---|---|---|
| Seed 7 (tuning) | 0.570 | 0.646 | 0.606 | 7 / 7 | 2 of 10 episodes |
| Seeds 101–105 (unseen) | 0.584 ± 0.020 | 0.661 ± 0.023 | 0.620 ± 0.021 | 35 / 35 | 2.2 per dataset |

On seed 7 the counts are 248 true positives, 187 false positives and 136 false negatives.

What limits the scores:
- **Recall:** the ramp at the start and end of each fault is labelled as a fault but looks normal, and contamination is capped at 2%.
- **Precision:** the 30-minute smoothing widens episodes a little beyond the labelled window.

Scenario-level detection, which is what drives incident creation, is complete.

## 2. Root cause ranking

### 2a. The 7 sample scenarios

The evidence is extracted from the true scenario window, then ranked by the Bayesian model.

| Scenario | True cause | Predicted | Posterior of true cause |
|---|---|---|---|
| S1 | cooling_failure | cooling_failure | 0.9997 |
| S2 | bearing_wear | bearing_wear | 0.9005 |
| S3 | valve_malfunction | valve_malfunction | 0.9822 |
| S4 | lubrication_deficiency | lubrication_deficiency | 0.9993 |
| S5 | seal_leakage | seal_leakage | 0.9477 |
| S6 | sensor_fault | sensor_fault | 0.9993 |
| S7 | motor_overload | motor_overload | 0.9989 |

### 2b. Randomized benchmark (120 instances, seed 2026)

There are 15 instances for each of the 8 modelled causes. Each instance has:
- a random compatible machine type;
- 14 days of normal data;
- a fault of random length (4–14 h) and severity (0.6–1.2×);
- the cause's error codes, each emitted with probability 0.7, so codes are often missing;
- a 15% chance of a spurious, unrelated alarm inside the window;
- cause-related maintenance context in only half of the cases.

The benchmark runs two variants:
- **Oracle window:** evidence comes from the true fault window. This isolates the ranking model.
- **End to end:** the Isolation Forest must find the fault, and the evidence comes from the detected episodes, exactly as in the app. An instance that is not detected counts as a miss.

| Variant | Detected | Top-1 | Top-3 |
|---|---|---|---|
| Oracle window | – | 0.875 | 1.000 |
| End to end | 0.975 | 0.833 | 0.975 |

Per cause (top-1):

| Cause | Oracle | End to end | Detected |
|---|---|---|---|
| Cooling system failure | 0.933 | 0.933 | 1.000 |
| Insufficient lubrication | 1.000 | 1.000 | 1.000 |
| Bearing wear | 1.000 | 1.000 | 1.000 |
| Shaft misalignment | **0.133** | **0.133** | 0.933 |
| Valve malfunction | 1.000 | 0.933 | 1.000 |
| Seal leakage | 0.933 | 0.800 | 1.000 |
| Motor overload | 1.000 | 1.000 | 1.000 |
| Sensor fault | 1.000 | 0.867 | 0.867 |

Most frequent confusions (oracle):

| True cause | Predicted as | Count |
|---|---|---|
| Shaft misalignment | Bearing wear | 12 |
| Cooling system failure | Other | 1 |
| Shaft misalignment | Other | 1 |
| Seal leakage | Valve malfunction | 1 |

Other measurements:
- **Graph candidate coverage: 1.00.** The knowledge-graph query proposed the true cause as a candidate in every instance.
- **Calibration signal:** the mean top posterior was 0.906 when top-1 was correct and 0.583 when it was wrong. A low top posterior is a useful flag. Even so, naive Bayes is overconfident, and the absolute values should not be read as real probabilities.
- **Mean posterior of the true cause:** 0.829.

**Misalignment vs bearing wear.** Both raise vibration, and the time-domain features cannot tell them apart. This is reported rather than tuned away. The right fix is spectral features (1× and 2× running-speed harmonics), not adjusted likelihoods.

## 3. Retrieval

For each sample scenario, the query is built from the observed symptoms, error codes and machine type, exactly as in the app (`rag/retriever.py`). The top 5 FAISS passages are retrieved. A passage counts as *supporting* the true cause when it contains one of that cause's keywords (`knowledge.py`). This is a simple, transparent relevance proxy, not human relevance judgement.

| Metric | Value |
|---|---|
| Hit@5: a supporting passage is in the top 5 | 1.000 |
| The top-1 passage supports the true cause | 0.714 |
| Mean precision@5 | 0.800 |

## 4. Feedback loop

The sample data is reloaded, all 7 scenarios are investigated, and each one is reviewed: confirmed if the top cause is right, otherwise rejected with the true cause. For each review, 8 checks run:
1. The feedback row is stored with its verdict and actual cause.
2. The investigation is marked reviewed.
3. The incident is marked confirmed.
4. The evidence records are marked reviewed and linked to the cause.
5. The maintenance action is stored.
6. The prior of the actual cause increases.
7. The priors still sum to 1.
8. Exactly one prior-history row with a reason is written per cause.

**Result: 56 / 56 checks passed.** The graph's review edges (`CONFIRMED_AS`, `RULED_OUT`, `HAD_INCIDENT`) are covered by `tests/test_feedback.py`.

## What these numbers do not show

- Accuracy on real plant data. There is no real data here.
- That the probabilities are calibrated. They are illustrative, and naive Bayes is overconfident.
- How compound faults (two causes at once) are handled. They are not modelled.
- How the system behaves with sensors this repo does not simulate.
