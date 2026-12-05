# Windowing and Inference

Purpose: define how persisted samples become model inputs and how predictions are stored and delivered without overstating their meaning.

## Window formation

- Maintain independent ordered streams per `(device_id, boot_id)`.
- Build fixed-size windows that start every *stride* samples (non-overlapping when stride = size). Window size and stride come from explicit runtime configuration: `DIGITALTWIN_WINDOW_SIZE` (stride = size) in demo mode, `DIGITALTWIN_LSTM_WINDOW_SIZE`/`DIGITALTWIN_LSTM_STRIDE` (600/100) in real mode (docs/adr/0001).
- A window contains exactly the six channels in the manifest's declared order: acceleration xyz and angular velocity xyz. Apply only explicit unit conversion/normalization required by the manifest.
- Do not form a window across a missing sequence number, a boot ID change, or a device boundary. After a gap, start a new contiguous run; do not interpolate unless a future model contract explicitly defines it.
- Persist each validated sample first. On restart, use persisted samples to reconstruct complete contiguous windows that have no recorded prediction. Enforce a unique window/model identity to prevent duplicate inference records.
- Define and test what happens to incomplete trailing windows: retain their samples and wait for additional contiguous telemetry; do not infer on a partial window.

## Detector boundary and modes

Expose a detector interface that accepts one complete, ordered model window and returns a binary fall/no-fall prediction plus score and model identity. MQTT, persistence, and simulator code depend on this interface, not a particular ML framework.

- **Demo mode (default for a clean Compose walkthrough):** deterministic test double configured to produce known outcomes for end-to-end testing. Every record/topic/dashboard must identify it as demo/test output. It is not a trained model and provides no accuracy evidence.
- **Real mode:** selected explicitly with `MODEL_MODE=real`. Runs the Keras LSTM `base-w-600` from `DIGITALTWIN_MODEL_PATH` (mounted read-only from the `fall-anomaly-detection` repository, not committed here); fails fast when the path is unset or missing.

The manifest must declare at least: model/version identity; artifact format and runtime; tensor shape and batch/time/channel layout; feature order; expected units; sample rate and window length; normalization/scaler values or artifact reference; output shape/meaning; binary label mapping; score interpretation and threshold. The model adapter validates input/output shape and finite outputs. Do not infer missing contract values from model filename or simulator settings.

## Prediction semantics and publication

A prediction is a binary model claim about its input window, not a confirmed fall. Ground-truth simulator labels remain separate. Each prediction records window sequence/time bounds, model version, detector mode, label, score, and creation time. Publish to `fall/v1/devices/{device_id}/inference` as defined in `01-telemetry-contract-and-simulator.md`.

Write the prediction and its MQTT outbox record in one transaction. A publisher sends pending outbox messages at QoS 1, then marks delivery after broker acknowledgement. Retry after transient failure/restart. Consumers may receive a duplicate result because QoS 1 is at-least-once; include stable prediction/window identity so consumers can deduplicate.

## Acceptance criteria

- Unit tests prove fixed-size windows at the configured stride, correct channel order, and reset behavior across gaps, devices, and boots.
- Restart recovery reconstructs eligible contiguous windows, skips already-recorded predictions, and does not process partial windows.
- Demo output is deterministic, clearly labeled, and never represented as LSTM inference.
- Real mode fails fast without the artifact/manifest and rejects mismatched input/output shapes or invalid values.
- A committed prediction always has an outbox row; pending outbox rows publish/retry and become delivered only after acknowledgement.
- Predictions are described and stored as model outputs, not confirmed real-world events.
