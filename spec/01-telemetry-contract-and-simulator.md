# Telemetry Contract and Simulator

Purpose: define one message contract shared by the simulator and ESP32 publisher, plus reproducible simulator behavior.

## MQTT telemetry

- Topic: `fall/v1/devices/{device_id}/telemetry`.
- Delivery: QoS 1.
- Encoding: UTF-8 JSON validated against the versioned Pydantic telemetry schema; reject malformed payloads and topic/payload device-ID mismatches.
- The following is a shape example, not a claim about a particular model's preprocessing configuration:

```json
{
  "schema_version": 1,
  "device_id": "demo-esp32-01",
  "boot_id": "b5ea3cb9-739a-4f02-81cf-92f87a754c1f",
  "seq": 42,
  "ts_utc": "2026-01-15T12:34:56.789Z",
  "accel": {"x": 0.12, "y": -0.08, "z": 9.79},
  "gyro": {"x": 0.01, "y": 0.02, "z": -0.01}
}
```

- `device_id` identifies a sensor stream. `boot_id` changes at each device restart. `seq` is a non-negative integer, increases for each sample within a boot, and is not reused within that boot. `(device_id, boot_id, seq)` is the deduplication identity.
- `ts_utc` is a timezone-aware UTC event timestamp. Firmware obtains wall time via NTP; simulator timestamps are deterministic for a fixed run configuration.
- `accel` is acceleration in m/s²; `gyro` is angular velocity in rad/s. Axis orientation and sensor mounting convention must be documented/configured for the hardware. Conversion from sensor-driver units occurs before publication when needed.
- The six model features are acceleration xyz and angular velocity xyz in the declared feature order. Any normalization or additional shaping belongs to the model adapter contract, not an undocumented change to the wire values.

## Inference topic

Publish predictions on a distinct per-device topic, proposed as `fall/v1/devices/{device_id}/inference`, at QoS 1. The result identifies the device and window, includes binary label and score, model version/mode, and window start/end times. Exact field names and score representation must be defined in the inference contract before implementation; do not call a prediction a confirmed fall.

## Simulator

- Provide a finite-run CLI suitable for Compose smoke tests and a configurable continuous mode if needed for dashboard demonstrations.
- Prefer deterministic replay of labeled six-axis sequences if a suitable dataset is later supplied. No labeled dataset is currently present.
- Until replay data exists, provide seeded synthetic sequences with clearly labeled normal/fall ground truth for offline evaluation. Same seed and configuration produce the same sample sequence and labels.
- Ground-truth labels are not included in MQTT telemetry and are never used as the detector's prediction.
- Support configurable device identity, start sequence/time, sample rate, seed, and number of samples/windows so tests can be repeatable. The actual trained model's sample rate/window contract is required for real-model mode, not guessed from the simulator defaults.

## Acceptance criteria

- Valid telemetry round-trips through schema serialization with explicit units and UTC timestamps.
- Invalid schema version, missing/non-finite axes, invalid timestamp, malformed JSON, or topic/payload identity mismatch is rejected without inference.
- Simulator and firmware use the same topic and payload schema.
- Duplicate QoS 1 deliveries remain identifiable by the same device/boot/sequence tuple.
- A fixed simulator seed reproduces the same generated records; labels never appear in published telemetry.
