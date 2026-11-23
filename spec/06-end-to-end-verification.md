# End-to-End Verification and Delivery Order

Purpose: provide a verification matrix and dependency order for implementing the agreed MVP in small, reviewable vertical slices.

## Implementation order

1. **Domain and contracts** — package skeleton, settings, telemetry/inference Pydantic schemas, topic parsing, contract tests.
2. **Runnable infrastructure and simulator** — Compose Mosquitto/PostgreSQL/migrations; broker credential/ACL setup; deterministic finite simulator publishing the contract; verify messages at the broker.
3. **Durable ingest** — async SQLAlchemy models/repositories, Alembic migration, validated idempotent sample persistence, duplicate/gap/reboot tests.
4. **Windowing and inference** — per-device contiguous non-overlapping windows, restart recovery, demo detector, real-model adapter/manifest validation, prediction + transactional outbox, retry publisher.
5. **Grafana** — provision PostgreSQL datasource/dashboard and verify readings/predictions after a simulator run.
6. **ESP32 firmware** — PlatformIO publisher parity, secret provisioning, hardware bench checks.
7. **Integrated acceptance** — repeat the documented clean-start workflow and test failure/recovery cases.

Each implementation phase should leave prior acceptance checks passing. Model accuracy evaluation is explicitly blocked until the pretrained artifact, preprocessing/scaler, and labeled evaluation data are provided.

## Verification matrix

| Boundary | Evidence required |
|---|---|
| Static/package | Python 3.13 environment resolves with `uv`; package imports as `digitaltwin`; lint/type checks pass. |
| Telemetry contract | Valid six-axis payload accepted; malformed, non-finite, wrong-version, invalid-time, or topic/device mismatch rejected. |
| Simulator | Fixed seed/config reproduces records; finite run exits; ground-truth labels remain outside MQTT payloads. |
| MQTT | QoS 1 client publish/subscribe works with configured credentials; unauthorized ACL operations fail; broker state persists across restart. |
| Persistence | Alembic migration is repeatable; async DB access works; duplicate `(device, boot, seq)` yields one sample; all records survive restart. |
| Windowing | Exact feature order/size; non-overlap; no cross-device/boot/gap windows; incomplete windows wait; restart rebuild avoids duplicate predictions. |
| Inference | Demo outputs deterministic and marked test-only; real mode fails fast without manifest/artifact and validates shapes/finite results when present. |
| Outbox | Prediction and outbox commit atomically; simulated publish failure leaves a retryable row; successful QoS 1 acknowledgement marks it delivered. |
| Grafana | Provisioning is automatic; device/time filters work; six channels use declared units; score/label and demo/real identity are visible. |
| Firmware | `pio run` succeeds; captured payload validates; sequence/boot/time/unit behavior and LAN ACLs pass bench checks. |

## End-to-end acceptance scenario

1. Start from a clean Compose deployment and wait for migrations/health checks.
2. Run the seeded simulator for a finite number of samples sufficient to produce complete windows.
3. Confirm unique telemetry rows, expected complete-window predictions, and corresponding outbox records in PostgreSQL.
4. Subscribe to telemetry and inference topics and verify both payload contracts and the demo mode label.
5. Open the provisioned Grafana dashboard and confirm the same device/time selection shows all six axes and its predictions.
6. Restart the worker during a controlled run; confirm contiguous-window recovery and outbox retry without duplicate sample/prediction records.
7. Repeat with a broker outage/unauthorized client and verify errors are observable without corrupting persisted history.
8. In real mode with no artifact/manifest, confirm startup fails with a clear configuration error rather than silently using the demo detector.

## Documentation handoff

Before implementation, provide the exact LSTM artifact format/path, model tensor shape and feature order, sample rate/window size, normalization/scaler, output semantics, and threshold. Also provide the labeled replay dataset if simulator replay should use recorded motion. These inputs are not present in the repository and are not assumed by this specification.
