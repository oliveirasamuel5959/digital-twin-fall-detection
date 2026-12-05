# 0002 — Avatar activity comes from a telemetry heuristic; falls only from the LSTM

- Status: accepted
- Date: 2026-12-05

## Context

The digital-twin frontend shows an avatar that should be still, walk or run like the wearer, and fall when
the system believes they fell. The LSTM detector is binary: it scores each inference window as Fall or
Normal. "Normal" covers sitting, standing, walking and jogging alike, so nothing at runtime says what the
wearer is doing when they are not falling.

The alternatives were:

- show only Normal vs Fallen, which makes a walking avatar a false claim whenever the wearer is still;
- train a multi-class activity model, which needs labeled data, a new artifact and new parity work
  (ADR 0001), and is out of scope for the final feature;
- estimate activity with a simple, explainable statistic of the raw telemetry.

## Decision

1. The **activity estimate** is the population standard deviation of acceleration magnitude over a rolling
   window of about 2 s, mapped to `still` / `walking` / `running` by two thresholds held in
   `configs/bridge.yaml`.
2. Thresholds are calibrated on waist-worn SisFall trials (the LSTM's training source), downsampled to 25 Hz.
   Median 2 s std of |a| (m/s²): sitting down slowly 0.27, walking slowly 1.6, walking quickly 3.2, jogging
   slowly 7.3, jogging quickly 9.3. Chosen thresholds: **still < 0.6 ≤ walking < 4.5 ≤ running**.
3. **Falls come only from predictions.** The activity estimate never opens, closes or suppresses a fall
   alert, and no prediction ever changes the activity estimate.
4. The estimate is computed in the bridge service, not in the browser, so every viewer sees the same value
   and the logic is tested in Python next to the rest of the runtime.

## Consequences

- The avatar can walk while the wearer walks, without claiming the model knows it.
- The heuristic is crude: a bumpy car ride reads as walking, a slow shuffle may read as still. That is
  acceptable for a visual mirror and is documented as such.
- Replacing it with a trained activity model later means swapping one function behind the same event; the
  UI does not change.
