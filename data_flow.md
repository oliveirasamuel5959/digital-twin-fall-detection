# Data Flow — Fall-Detection Digital Twin

> Where data originates, how it transforms, where it ends up.

## Phyphox HTTP source to canonical telemetry

**Source:** iPhone Phyphox Remote Access. Once, `GET {PHYPHOX_BASE_URL}/get?acc_time&gyro_time` (start from now); then every 100 ms, `GET /get` for every accelerometer and gyroscope reading after the newest one already received (`accX=<t>|acc_time&…&gyro_time=<t>`).
**Sink:** MQTT topic `fall/v1/devices/{device_id}/telemetry` at QoS 1, consumed by the existing worker below.
**Transformations:** Bounded HTTP fetch (a failed poll is repeated from the same thresholds, so nothing is lost); validate status and equal-length sensor buffers; drop non-finite readings; advance per-sensor thresholds; align both sensors on a 25 Hz grid of sensor time by linear interpolation, never across a gap over 3 s; map experiment time to UTC with an anchor taken at a run's first receipt; publish each grid point as a `TelemetrySample` with the process boot ID and next sequence, retrying the identical sample on broker failure; skip one sequence number at a break (sensor gap, pause, session change). Nothing is stored by the producer.
**Shape at each step:** HTTP JSON `{"buffer": {name: {"buffer": [...]}}, "status": {...}}` → `SensorBatch` (per-sensor `(t, x, y, z)` rows) → 25 Hz `StreamSample` (UTC time, six values, break flag) → `TelemetrySample` → MQTT JSON.
**Source:** `src/digitaltwin/producers/phyphox.py`, `src/digitaltwin/producers/resample.py`, `spec/05-phyphox-mqtt-source.md`.

## Inbound telemetry to prediction (existing digitaltwin runtime)

**Source:** MQTT topic `fall/v1/devices/{device_id}/telemetry`.
**Sink:** PostgreSQL telemetry samples, then prediction and outbox records.
**Transformations:** Validate topic and payload/device identity; idempotently persist the sample; for each new sample, read only that device/boot stream from just after the last window predicted before it (startup recovery reads the whole history); assemble complete contiguous windows; skip windows with an existing prediction for the detector version; run the configured detector; atomically persist prediction plus serialized outbox message.
**Shape at each step:** MQTT JSON → `TelemetrySample` → `TelemetrySampleRecord` → ordered six-feature window → detector output / `InferenceResult` → `PredictionRecord` + `OutboxRecord`.
**Source:** `src/digitaltwin/worker.py`, `src/digitaltwin/windowing.py`, `src/digitaltwin/repositories/inference_repository.py`, `src/digitaltwin/ingest.py`, `spec/03-windowing-and-inference.md:4-26`.

## Fall-detection prototype persistence foundations

**Source:** Versioned telemetry and recording-session contracts in `src/fall_detection/schemas/`.
**Sink:** PostgreSQL `fall_session`, `fall_telemetry_sample`, derived activity/event, and simulation ground-truth tables.
**Transformations:** Persisted sessions own their telemetry and derived outputs through foreign keys; telemetry idempotency is keyed by device/session/boot/sequence; simulator ground truth has a separate table and is not included in detector input schemas.
**Shape at each step:** `Session` / `TelemetrySample` / derived event contracts → ORM records in `src/fall_detection/models/` → Alembic revision `0002`.
**Source:** `src/fall_detection/schemas/`, `src/fall_detection/models/`, `alembic/versions/0002_fall_detection_schema.py`.

## Grafana dashboard reads

**Source:** PostgreSQL `telemetry_sample` and `prediction` records, accessed by the dedicated `grafana_reader` role.
**Sink:** Locally bound Grafana dashboard panels and prediction table.
**Transformations:** The device selector and dashboard time picker constrain persisted queries; telemetry uses `event_time`, predictions use `window_end_utc`. The reader is limited to `SELECT` on those two tables and has no access to prototype `fall_*` tables.
**Shape at each step:** PostgreSQL sample/prediction rows → Grafana PostgreSQL datasource → acceleration, angular-velocity, prediction charts and prediction table.
**Source:** `docker-compose.yaml`, `docker/postgres/grafana-reader.sql`, `grafana/provisioning/datasources/postgres.yaml`, `grafana/dashboards/fall-detection.json`.

## Prediction publication

**Source:** Pending PostgreSQL outbox records.
**Sink:** MQTT topic `fall/v1/devices/{device_id}/inference` and the outbox delivery state.
**Transformations:** Publish serialized inference result at QoS 1; after broker acknowledgment, mark delivered; on failure, retain pending for retry.
**Shape at each step:** `OutboxRecord(topic, payload, state)` → MQTT JSON inference payload → delivered outbox state.
**Source:** `src/digitaltwin/worker.py`, `src/digitaltwin/publisher.py`, `src/digitaltwin/repositories/inference_repository.py`, `spec/03-windowing-and-inference.md:22-26`.

## Simulator evaluation labels

**Source:** Deterministic simulator window generation.
**Sink:** In-memory evaluation metadata only; never production telemetry or prediction input truth.
**Transformations:** Generate window-level labels alongside samples without placing labels in MQTT telemetry payloads.
**Shape at each step:** `WindowLabel` → evaluation-only metadata; MQTT contains `TelemetrySample` alone.
**Source:** `src/digitaltwin/simulator/generator.py:1-4`, `src/digitaltwin/simulator/generator.py:51-60`.

## Twin state to the avatar

**Source:** MQTT `fall/v1/devices/+/telemetry` and `fall/v1/devices/+/inference`, read by the bridge's read-only `bridge` identity.
**Sink:** Browsers on `GET /api/events` (Server-Sent Events); acknowledgements come back on `POST /api/alerts/{id}/ack`.
**Transformations:** Validate both payload contracts against their topics; follow one device (configured, or the first to send while none is online and no alert is open); presence from receive time (offline after 3 s of silence); activity estimate from the std of acceleration magnitude over 2 s; fall alerts opened and extended by fall predictions, closed only by acknowledgement; broadcast the whole snapshot on every change, latest-wins per viewer. Nothing is persisted.
**Shape at each step:** MQTT JSON → `TelemetrySample` / `InferenceResult` → `Twin` state → snapshot JSON `{device_id, online, activity, alert}` → SSE `twin` event → avatar pose (frontend reducer).
**Source:** `src/digitaltwin/bridge/`, `frontend/src/avatar/machine.ts`, `spec/07-digital-twin-avatar.md`.
