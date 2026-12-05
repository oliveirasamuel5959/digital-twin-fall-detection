# End-to-End Verification and Delivery Order

Purpose: define the verification matrix and delivery order for the MVP, including the Phyphox iOS HTTP producer and end-to-end software path.

## Implementation order

1. **Domain and contracts** — package skeleton, settings, telemetry/inference Pydantic schemas, topic parsing, contract tests.
2. **Runnable infrastructure and simulator** — Compose Mosquitto/PostgreSQL/migrations; broker credential/ACL setup; deterministic finite simulator publishing the canonical contract; verify messages at the broker.
3. **Durable ingest** — async SQLAlchemy models/repositories, Alembic migration, validated idempotent sample persistence, duplicate/gap/reboot tests.
4. **Windowing and inference** — per-device contiguous non-overlapping windows, restart recovery, demo detector, real-model adapter/manifest validation, prediction + transactional outbox, retry publisher.
5. **Grafana** — provision PostgreSQL datasource/dashboard and verify readings/predictions after a simulator run.
6. **Phyphox iOS HTTP producer** — read every new accelerometer and gyroscope reading from Phyphox Remote Access `/get` and publish them as canonical telemetry on a fixed 25 Hz grid, timestamped with sensor time. Keep the existing worker and telemetry contract unchanged. Implemented in software; live iPhone verification pending. ESP32/MPU6050 firmware is deferred.
7. **Integrated acceptance** — repeat the documented clean-start software workflow, exercise the Phyphox producer when an iPhone is available, and test failure/recovery cases.

Each implementation phase should leave prior acceptance checks passing. Model accuracy evaluation is explicitly blocked until the pretrained artifact, preprocessing/scaler, and labeled evaluation data are provided. The Phyphox bench checks are pending until an iPhone running the selected experiment is available; the producer's automated tests use synthetic `/get` responses and fake clock/MQTT seams, which verify the software behaviour but not device behaviour.

## Verification matrix

| Boundary | Evidence required |
|---|---|
| Static/package | Python 3.13 environment resolves with `uv`; package imports as `digitaltwin`; lint/type checks pass. |
| Telemetry contract | Valid six-axis canonical payload accepted; malformed, non-finite, wrong-version, invalid-time, or topic/device mismatch rejected. |
| Simulator | Fixed seed/config reproduces records; finite run exits; ground-truth labels remain outside MQTT payloads. |
| MQTT | QoS 1 client publish/subscribe works with configured credentials; unauthorized ACL operations fail; broker state persists across restart. |
| Persistence | Alembic migration is repeatable; async DB access works; duplicate `(device, boot, seq)` yields one sample; all records survive restart. |
| Windowing | Exact feature order/size; configured stride (overlap in real mode); no cross-device/boot/gap windows; incomplete windows wait; restart rebuild avoids duplicate predictions. |
| Inference | Demo outputs deterministic and marked test-only; real mode fails fast without manifest/artifact and validates shapes/finite results when present. |
| Outbox | Prediction and outbox commit atomically; simulated publish failure leaves a retryable row; successful QoS 1 acknowledgement marks it delivered. |
| Grafana | Provisioning is automatic; device/time filters work; six channels use declared units; score/label and demo/real identity are visible. |
| Phyphox `/get` parser | All six buffers present, non-empty, finite and numeric; any missing/invalid value or HTTP/JSON failure rejects the poll with no zero fallback and no sequence consumed. |
| Phyphox producer | Incremental reads lose nothing across network stalls; fixed 25 Hz output at QoS 1 with sensor-time `ts_utc`; breaks (one skipped `seq`) only on sensor gaps over 3 s, pauses and session changes; identical-sample publish retry; producer ACL is write-only on its own telemetry topic; worker stays unchanged. |
| iPhone bench (pending) | Buffer names, reachability, units/axes, gravity baseline, achieved poll rate and foreground/interruption behaviour are measured on the target iPhone. |

## End-to-end acceptance scenario

### Software path (runnable without an iPhone)

1. Start from a clean Compose deployment and wait for migrations/health checks.
2. Run the seeded simulator for a finite number of samples sufficient to produce complete windows.
3. Confirm unique telemetry rows, expected complete-window predictions, and corresponding outbox records in PostgreSQL.
4. Subscribe to telemetry and inference topics and verify both payload contracts and the demo mode label.
5. Open the provisioned Grafana dashboard and confirm the same device/time selection shows all six axes and its predictions.
6. Restart the worker during a controlled simulator run; confirm contiguous-window recovery and outbox retry without duplicate sample/prediction records.
7. Repeat with a broker outage/unauthorized client and verify errors are observable without corrupting persisted history.
8. In real mode with no artifact/manifest, confirm startup fails with a clear configuration error rather than silently using the demo detector.

### Live Phyphox path (requires an iPhone)

1. Enable Phyphox Remote Access on an experiment exposing `accX`, `accY`, `accZ`, `gyroX`, `gyroY`, `gyroZ`; set `PHYPHOX_BASE_URL` and the producer credentials in local `.env`, regenerate the broker password file, and start `docker compose --profile phyphox up -d phyphox-producer`.
2. Confirm telemetry rows for the producer's device appear in PostgreSQL with one `boot_id` per producer run and increasing `seq`, and that the worker ingests them unchanged.
3. Stop the experiment or switch to one missing an axis; confirm polls are rejected and logged, nothing is published and no sequence number is consumed.
4. Stop the broker briefly; confirm the producer retries the identical sample and resumes without duplicate rows once the broker returns.
5. Restart the producer; confirm a new `boot_id` and that no inference window crosses the restart.
6. Confirm the Grafana device selector shows the phone-sourced readings and predictions, distinguished by device identity from simulator data.
7. Verify the producer identity can write only its own telemetry topic; unauthorized operations fail and are observable in broker logs.
8. Record the published rate and breaks, failed polls, at-rest gravity baseline, axis mapping and foreground/background behaviour. `ts_utc` is sensor time anchored to the host clock, so absolute time carries the anchor's network latency. Keep the iPhone bench acceptance pending until these are recorded.

## Documentation handoff

Before real-model inference is enabled, provide the exact LSTM artifact format/path, model tensor shape and feature order, sample rate/window size, normalization/scaler, output semantics, and threshold. Also provide labeled replay data if simulator replay should use recorded motion. These inputs are not present in the repository and are not assumed by this specification. Before live Phyphox bench acceptance, record the actual iPhone/Phyphox version, experiment buffer names, achieved poll rate, axis convention, and interruption behavior.
