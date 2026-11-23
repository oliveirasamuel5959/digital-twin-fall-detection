# Runtime and Persistence

Purpose: specify the container boundary, broker access, Python service responsibilities, and durable data model.

## Compose runtime

Run the MVP services using Docker Compose:

- **Mosquitto**: receives telemetry and serves prediction publications; persist broker state and enable authenticated client access with per-device credentials/ACLs. Expose the listener needed for ESP32 LAN access and document the host address/port configuration.
- **Telemetry topic:** `fall/v1/devices/{device_id}/telemetry`; use the shared payload and identity rules in `01-telemetry-contract-and-simulator.md`.
- **PostgreSQL**: stores validated samples, predictions, and pending/delivered outbox records in a persistent volume.
- **Migration job**: runs Alembic migrations once; the worker starts only after successful migration.
- **Python worker**: subscribes to telemetry, validates it, persists samples, coordinates inference/window processing, and drains the prediction outbox.
- **Simulator**: a finite-run/optional-profile client that publishes to Mosquitto using the same contract and credentials as defined for clients.
- **Grafana**: provisioned to query PostgreSQL directly. Dashboard details are in `04-observability-dashboard.md`.

Configuration and secrets are supplied by environment/config files; provide a safe `.env.example`, never commit real passwords or firmware secrets. Broker credentials and ACL setup must be documented for local Compose and LAN-connected devices. Bind exposed services only as required and document the risk boundary of the development deployment.

## Python boundaries

Use `src/digitaltwin` imports with separate responsibilities for configuration, telemetry/inference schemas, MQTT subscription/publication, processing/window logic, detector interface/adapters, persistence models/repositories, and simulator sources. Keep SQLAlchemy ORM models in `models/` and Pydantic validation contracts in `schemas/`, as requested. Database engine/session operations are asynchronous. Avoid embedding model implementation in MQTT parsing or persistence code.

## Persistence concepts

At minimum define durable records for:

- **Device** (or a device identity represented on each record): device ID and any required metadata.
- **Telemetry sample**: device ID, boot ID, sequence, UTC event time, server receive time, six SI-unit values, schema version; unique constraint on `(device_id, boot_id, seq)`.
- **Prediction**: device/boot identity, window's first/last sequence and event-time bounds, binary result/score, detector mode, model version, creation time. Uniquely identify the input window/model identity so recovery cannot emit duplicate predictions.
- **Outbox message**: durable serialized inference publication, topic, delivery state, creation/attempt timestamps, and enough data to retry safely.

Use PostgreSQL timestamp-with-time-zone for event/receive times. Persist a validated sample before it can contribute to inference. Preserve all sample and prediction history; do not add automated cleanup to the MVP.

## Delivery and duplicate handling

MQTT QoS 1 can redeliver. Sample insertion must be idempotent on the unique device/boot/sequence key. The consumer should only infer from accepted/persisted samples. Prediction and outbox insertion occur atomically in a database transaction; a separate publisher retries pending outbox records and marks them delivered after broker acknowledgement. On worker restart, pending publications remain durable.

The worker must recover contiguous, not-yet-inferred windows from persisted samples after restart. It must not bridge sequence gaps or boot IDs. Exact recovery bookkeeping and transaction boundaries are to be tested before implementation is considered complete.

## Schema management

Use Alembic migrations, not implicit `create_all` on worker startup. Compose runs migrations as a one-shot dependency before the worker. The migration path must be repeatable and its completion/failure observable in Compose logs.

## Acceptance criteria

- A clean Compose startup provisions broker/database, applies migrations, starts the worker, and makes Grafana available.
- The ESP32 can connect to the configured LAN broker using its own credentials; an unauthorized client cannot publish/subscribe outside its ACL.
- Repeated delivery of the same telemetry identity creates one sample row.
- Samples, predictions, and outbox records survive service/container restarts through persistent database storage.
- Pending outbox messages are retried after worker restart; no prediction row can be duplicated by recovery.
