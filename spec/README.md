# Fall-Detection Digital Twin: Specification Index

Purpose: index the agreed product scope and the small, independently verifiable implementation specifications. These documents define intended behavior; implementation status is summarized below.

## Scope

Specify an MVP that carries iPhone motion telemetry from Phyphox (or simulated telemetry) through MQTT to Python processing, persists samples and predictions in PostgreSQL, and visualizes them in Grafana. The Phyphox path uses a Python producer that polls Phyphox Remote Access over HTTP and publishes the existing canonical telemetry contract: every new sensor reading is fetched, aligned to a fixed 25 Hz grid and timestamped with sensor time. Python 3.13, `uv`, `src/digitaltwin`, Pydantic, async SQLAlchemy, and Docker Compose are required.

The first runtime excludes FIWARE/Orion/Cygnus; they are added later as an opt-in context layer beside the pipeline (spec/08, ADR 0003). The repository currently has no model artifact, scaler, or labeled dataset. Demo mode therefore uses a clearly identified deterministic test detector; real-model mode requires the actual artifact and a versioned contract manifest and must fail clearly when either is absent.

## Phases

1. [Product and domain](00-product-and-domain.md) — scope, actors, domain terms, invariants, and known limitations.
2. [Telemetry contract and simulator](01-telemetry-contract-and-simulator.md) — MQTT payload, identity/order semantics, units, and simulation sources.
3. [Runtime and persistence](02-runtime-and-persistence.md) — Compose services, broker security, Python boundaries, PostgreSQL, and migrations.
4. [Windowing and inference](03-windowing-and-inference.md) — contiguous windows, detector modes, result persistence, and reliable MQTT publication.
5. [Observability dashboard](04-observability-dashboard.md) — Grafana datasource, filters, panels, and dashboard checks.
6. [Phyphox iOS HTTP source](05-phyphox-mqtt-source.md) — Remote Access `/get` polling, strict six-axis validation, approximate receive-time timestamps, target poll rate, and producer MQTT permissions; ESP32 firmware is deferred.
7. [End-to-end verification](06-end-to-end-verification.md) — acceptance matrix and implementation order.
8. [Digital-twin avatar](07-digital-twin-avatar.md) — read-only bridge (activity estimate, presence, fall alerts over SSE) and the 3D avatar frontend that mirrors them.
9. [FIWARE context layer](08-fiware-context.md) — opt-in profile: device presence, wearer activity, latest prediction and fall alerts into Orion via IoT Agent JSON; Cygnus history in PostgreSQL; a Context History dashboard.
10. [Metrics and evaluation](09-metrics-and-evaluation.md) — acquisition rate, payload and volume per topic, hop/pipeline/detection latency (p50/p95/p99), inference time, detection quality, FIWARE context cost and resources; workloads, plots and targets for the PEL220 report.

## Cross-phase decisions

- Keep all validated samples and prediction results for the MVP; no automated retention cleanup.
- Predictions are model outputs, not confirmed real-world falls. Replay/synthetic ground truth is evaluation-only and is never sent as telemetry truth.
- Use QoS 1, device/boot/sequence idempotency, persistent broker storage, and per-device broker credentials/ACLs for LAN access.
- Persist a sample before using it for inference. Do not join windows across missing sequence numbers or boot IDs. Recover eligible windows after restart and do not persist duplicate predictions.
- Persist each prediction with a transactional outbox row in one database transaction; publish pending results at QoS 1 with retry.

## Implementation status

The implementation has progressed beyond specifications-only: domain contracts, simulator/runtime, durable ingest, and windowing/inference are present in the repository. Grafana provisioning and the first dashboard are implemented in this phase; see `04-observability-dashboard.md`. The Phyphox HTTP producer is implemented and covered by automated tests; its live iPhone bench checks are pending. ESP32/MPU6050 support is deferred, and full integrated acceptance remains outstanding. Model accuracy evaluation remains blocked until a real artifact, preprocessing/scaler, and labeled evaluation data are provided. The FIWARE context layer (spec/08) is implemented behind the `fiware` Compose profile. The metrics instrumentation of spec/09 (probe, `inference_ms`, report, metrics dashboard, guide 8) is implemented; the S1–S5 measurement runs are pending.
