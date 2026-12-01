# Fall-Detection Digital Twin: Specification Index

Purpose: index the agreed product scope and the small, independently verifiable implementation specifications. These documents define intended behavior; implementation has not started.

## Scope

Specify an MVP that carries ESP32 IMU telemetry (or simulated telemetry) through MQTT to Python processing, persists samples and predictions in PostgreSQL, and visualizes them in Grafana. Python 3.13, `uv`, `src/digitaltwin`, Pydantic, async SQLAlchemy, and Docker Compose are required.

The first runtime excludes FIWARE/Orion/Cygnus. The repository currently has no model artifact, scaler, or labeled dataset. Demo mode therefore uses a clearly identified deterministic test detector; real-model mode requires the actual artifact and a versioned contract manifest and must fail clearly when either is absent.

## Phases

1. [Product and domain](00-product-and-domain.md) — scope, actors, domain terms, invariants, and known limitations.
2. [Telemetry contract and simulator](01-telemetry-contract-and-simulator.md) — MQTT payload, identity/order semantics, units, and simulation sources.
3. [Runtime and persistence](02-runtime-and-persistence.md) — Compose services, broker security, Python boundaries, PostgreSQL, and migrations.
4. [Windowing and inference](03-windowing-and-inference.md) — contiguous windows, detector modes, result persistence, and reliable MQTT publication.
5. [Observability dashboard](04-observability-dashboard.md) — Grafana datasource, filters, panels, and dashboard checks.
6. [ESP32 firmware](05-esp32-firmware.md) — DevKit + MPU6050 publisher, secrets, time, and hardware checks.
7. [End-to-end verification](06-end-to-end-verification.md) — acceptance matrix and implementation order.

## Cross-phase decisions

- Keep all validated samples and prediction results for the MVP; no automated retention cleanup.
- Predictions are model outputs, not confirmed real-world falls. Replay/synthetic ground truth is evaluation-only and is never sent as telemetry truth.
- Use QoS 1, device/boot/sequence idempotency, persistent broker storage, and per-device broker credentials/ACLs for LAN access.
- Persist a sample before using it for inference. Do not join windows across missing sequence numbers or boot IDs. Recover eligible windows after restart and do not persist duplicate predictions.
- Persist each prediction with a transactional outbox row in one database transaction; publish pending results at QoS 1 with retry.

## Implementation status

The implementation has progressed beyond specifications-only: domain contracts, simulator/runtime, durable ingest, and windowing/inference are present in the repository. Grafana provisioning and the first dashboard are implemented in this phase; see `04-observability-dashboard.md`. ESP32 firmware and full integrated acceptance remain outstanding. Model accuracy evaluation remains blocked until a real artifact, preprocessing/scaler, and labeled evaluation data are provided.
