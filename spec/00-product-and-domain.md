# Product and Domain

Purpose: define the MVP's domain language, boundaries, and safety-relevant invariants before implementation.

## Goal

Demonstrate a complete telemetry-to-prediction path for fall detection: an ESP32 IMU or MQTT simulator emits six-axis motion samples; a Python service validates and persists samples, builds model-sized windows, and stores/publishes binary model predictions; Grafana displays the readings and predictions.

## In scope

- Python 3.13 application managed with `uv`, imported from `src/digitaltwin`.
- Pydantic validation schemas; SQLAlchemy models and asynchronous PostgreSQL access.
- Docker Compose services for Mosquitto, PostgreSQL, the Python worker/simulator, database migration, and Grafana.
- A deterministic simulator and ESP32 DevKit + MPU6050 publisher firmware.
- A detector interface with an explicit deterministic demo test double and a real-model mode gated on a provided artifact and manifest.
- Persisted validated telemetry and inference records; Grafana queries PostgreSQL.

## Out of scope for the first runtime

- FIWARE Orion, Cygnus, NGSI entities, or an IoT Agent. The lecture PDFs in `knowledge/` are background only; they do not change the selected direct MQTT → Python → PostgreSQL path.
- Alert delivery to external systems, automatic retention cleanup, and claims that model output confirms an actual fall.
- Shipping a pretrained model or claiming real-model predictions before the model files and contract are supplied.

## Domain vocabulary

- **Device**: a physical ESP32 or simulator identity that emits motion telemetry.
- **Boot**: one device runtime session, identified by a boot ID. Sequence values are monotonic within a boot; a reboot starts a new boot ID.
- **Telemetry sample**: one timestamped six-axis observation: acceleration xyz and angular velocity xyz.
- **Sample sequence**: monotonically increasing per device boot; used to detect duplicates and gaps.
- **Inference window**: a fixed-size ordered set of gap-free samples for one device and boot; consecutive windows start one detector-defined stride apart and overlap when the stride is smaller than the size (see docs/adr/0001).
- **Prediction**: binary fall/no-fall model output for one inference window, with score/label interpretation controlled by the manifest. It is not confirmed ground truth.
- **Ground-truth label**: simulator/replay evaluation metadata, never included as a production telemetry claim or substituted for inference output.
- **Demo detector**: deterministic test double for exercising the data path; its outputs must be visibly identified as demo-only, not presented as LSTM results.
- **Outbox record**: durable pending publication associated with a committed prediction, allowing eventual MQTT delivery after retries.

## System boundary

```mermaid
flowchart LR
  source[ESP32 or simulator] -->|versioned JSON telemetry, QoS 1| broker[Mosquitto]
  broker --> worker[Python validation, persistence, windowing, detector]
  worker -->|samples, predictions, outbox| db[(PostgreSQL)]
  worker -->|pending predictions, QoS 1| broker
  db --> grafana[Grafana]
```

## Invariants

1. Every accepted sample identifies its device, boot, sequence, UTC event time, and six readings with explicit units.
2. A repeated `(device_id, boot_id, seq)` is idempotent and must not create a second sample.
3. Windows never cross device IDs, boot IDs, or sequence gaps.
4. No sample is inferred before it is persisted. Recovery may rebuild windows from persisted contiguous samples, but an already recorded window must not produce a duplicate prediction.
5. Each prediction is tied to one window and model identity/mode. Demo outputs are distinguishable from real-model outputs.
6. Only the model output is stored/published as a prediction; simulator labels remain evaluation metadata.
7. Samples and prediction history are retained without automated cleanup in the MVP.

## Known limitation

No LSTM artifact, preprocessing/scaler data, or labeled sequence file is present in the repository. Until supplied, demo mode verifies system mechanics only; it does not validate fall-detection accuracy. Real mode must fail fast unless a real artifact and complete versioned manifest are configured.
