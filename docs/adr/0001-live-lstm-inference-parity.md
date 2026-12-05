# 0001 — Live LSTM inference mirrors the offline script, not the training conditions

- Status: accepted
- Date: 2026-12-05

## Context

The trained Keras LSTM (`base-w-600`, from the `fall-anomaly-detection` repository) takes 600 samples of
six features and returns softmax probabilities for `[Fall, Normal]`. It was trained on SisFall:
200 Hz, acceleration in g, standardized by a `StandardScaler` fitted on the training windows. That scaler
was never saved.

The offline script `src/app/inference.py` runs the model on Phyphox CSVs (about 26 Hz, m/s²). It rotates
acceleration and gyroscope by −π about z, cuts windows of 600 with stride 100, fits a fresh
`StandardScaler` on the recording being scored and takes the argmax. Its plots are the results the team has
validated by eye.

The worker now has to run the same model live, on telemetry that arrives one sample at a time.

## Decision

1. **Overlapping windows.** An inference window is 600 gap-free samples, and a new one starts every 100
   samples (each detector defines its own size and stride; the demo detector keeps size = stride = 100).
2. **No resampling.** Samples are fed at the rate they arrive, as the offline script does, even though
   600 samples then cover 12–23 s instead of the 3 s the model was trained on.
3. **Each window is standardized on its own** (per-feature mean and population standard deviation over its
   600 rows). The offline script's "fit on the whole recording" has no live equivalent, and fitting on the
   stream so far would make a window's result depend on when it was computed.
4. **The −π rotation about z** is applied to the model input only; stored telemetry stays as received.

## Consequences

- Live predictions resemble the offline plots but do not match them window for window, because the
  offline scaler sees the whole recording.
- Re-running a window (restart recovery, replay) always gives the same result.
- The model still sees data that differs from its training data in rate and, before scaling, in units.
  Per-window scaling hides the unit difference but also removes absolute magnitude from each window.
- The validated CSVs come from the `fall-anomaly-detection` collector, which subtracts 9.81 from AccY; live
  telemetry keeps gravity. Per-window scaling removes any constant per-feature offset, so the model input is
  the same either way, and the live path does not copy the subtraction.

## Future work

- Save the training scaler in the training repository and use it here instead of per-window scaling.
- Resample live telemetry to the training rate, or retrain on data at the live rate.
