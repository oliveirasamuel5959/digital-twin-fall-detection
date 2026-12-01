# Fall-Detection Digital Twin MVP Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local, controlled prototype that streams repeatable six-axis IMU samples through MQTT, persists them and experimental derived outputs, and visualizes coarse activity states in a browser.

**Architecture:** One Python package runs as separate API/WebSocket, MQTT worker, and simulator processes. PostgreSQL is the durable source of truth; the worker signals committed changes with `LISTEN/NOTIFY`, and the API reads snapshots and streams selected updates to a display-only browser client. Docker Compose runs the backend roles, PostgreSQL, Mosquitto, and a Vite/Three.js frontend locally. Omniverse Kit/USD and ESP32 hardware are later phases, not MVP runtime dependencies.

**Tech Stack:** Python 3.13, Pydantic v2, SQLAlchemy async, Alembic, FastAPI, PostgreSQL, Mosquitto MQTT QoS 1, Docker Compose, Vite, plain JavaScript, Three.js, OpenUSD for learning and later Kit integration.

---

## Assumptions and boundaries

- This is a research/learning prototype for one consenting wearer in controlled experiments. It is not a clinical device, emergency alerting system, or validated fall detector.
- The MVP starts with simulator-only data. No staged human falls are needed for detector tests.
- The first local visualization is Three.js because the available Fedora laptop has Intel Iris Xe graphics and no NVIDIA GPU/driver. The Kit viewport is deferred until a compatible RTX environment is available; CPU-only USD authoring/learning can proceed earlier.
- Python owns activity classification and suspected-fall event decisions. The browser and future Kit extension render those outputs; neither classifies raw samples.
- MQTT transports raw telemetry only. Derived state is persisted and delivered to visualizations through the API's WebSocket feed.
- Real data uses pseudonymous device IDs, is deleted as a complete session after 30 days, and must not be collected until consent and retention procedures are actually in place. Simulated development runs are retained.
- Keep the existing Git history, `CLAUDE.md`, `.claude/settings.json`, `knowledge/*.pdf`, and `.env.example` (update the example rather than delete it). Do not delete or overwrite current project files until the exact file list is reviewed and approved. Add this plan without disturbing the user's pre-existing staged/unstaged changes.
- Suggested initial contracts to freeze in Task 1: MQTT topic `fall/v1/devices/{device_id}/telemetry`; WebSocket path `/ws/sessions/{session_id}`; timestamps are UTC; acceleration is m/s²; angular velocity is rad/s; message schemas carry a version. If implementation reveals a conflict, stop and ask before changing the agreed domain behavior.
- Detector windows and rule thresholds are not yet numerically agreed. Task 7 must use synthetic fixtures to choose and document conservative, configurable demo parameters before implementing detector behavior; never present them as real-world validated thresholds.

## Agreed target structure

```text
.
├── alembic/                         # schema migrations
├── configs/
│   ├── detector.yaml                # non-secret window/rule parameters
│   └── simulator.yaml               # reproducible scenarios and sample rate
├── docker/
│   └── mosquitto/                   # broker listeners, auth/ACL configuration
├── frontend/                        # Vite + plain JS + Three.js browser client
├── src/fall_detection/
│   ├── api/                          # FastAPI app, WebSocket endpoint
│   ├── mqtt_worker/                  # telemetry consumer process
│   ├── mqtt_simulation/              # scripted CLI producer
│   ├── models/                       # SQLAlchemy ORM entities only
│   ├── repositories/                 # database access
│   ├── schemas/                      # Pydantic contracts
│   ├── services/                     # session, ingest, window, detector, retention
│   ├── config.py                     # settings and YAML loading
│   └── database.py                   # async engine/session lifecycle
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
├── compose.yaml
├── .env.example
└── pyproject.toml
```

### Domain/data contracts to define before implementations

- `TelemetrySample`: schema version, pseudonymous `device_id`, `session_id`, `boot_id`, increasing `seq`, UTC event timestamp, and `ax/ay/az/gx/gy/gz` in agreed SI units. Idempotency key: `(device_id, session_id, boot_id, seq)`.
- `Session`: ID, device ID, source (`simulated` or `real`), status (`running`, `completed`, `interrupted`), started/ended timestamps, and scenario ID only for simulated runs.
- `ActivityTransition`: session ID, event timestamp, state (`stationary`, `walking`, `running`, `unknown`). Store transitions, not one duplicate row per sample.
- `SuspectedFallEvent`: session ID, timestamp, optional sequence/window bounds, fixed event type `suspected_fall`; no confidence score and no confirmed-fall claim.
- `SimulationGroundTruth`: scenario/session and labeled time/sequence ranges, held in a separate evaluation table or record. It must never be an input to detector services or inference schemas.
- Deleting a real session removes its samples, activity transitions, suspected-fall events, and associated labels as one unit. Simulated runs are exempt from expiry. Operational logs contain neither sensor payloads nor personal identifiers.

## Milestones

### Milestone 0 — Review the reset boundary (no destructive work)

1. Compare the proposed target structure with the actual `git status` and tracked-file inventory.
2. Present an exact path-by-path keep/replace/delete list covering current app code, tests, Alembic history, deployment files, specs, and generated docs. Flag `LICENSE` for a separate decision; do not discard it implicitly.
3. Preserve the user's pre-existing staged and unstaged changes. Do not use `git reset`, broad `git add`, or deletion commands.
4. Wait for explicit approval of the exact paths before removing or replacing anything. Until then, implementation work must be additive and isolated from those paths.

**Gate:** no destructive operation until the user approves the exact list. Verify `git status --short` before and after any approved reset operation.

### Milestone 1 — Freeze contracts and scaffold the clean package

1. Agree the telemetry topic, telemetry JSON fields, sequence/idempotency key, session API/CLI ownership, derived-state WebSocket event shapes, stale/interrupt semantics, and units.
2. Create the Python package skeleton, dependency/configuration layout, frontend skeleton, and test directories only after the reset gate is approved (or in a separate additive branch if the gate is not approved).
3. Define public Pydantic schemas and TypeScript/JavaScript-facing JSON examples first; validate schemas with unit tests before any MQTT or API implementation.
4. Set up formatting/type/test commands and a development `.env.example`; never add working credentials.

**Files:** `pyproject.toml`, `src/fall_detection/{__init__.py,config.py,database.py}`, `src/fall_detection/schemas/{telemetry.py,session.py,derived.py}`, `configs/{detector.yaml,simulator.yaml}`, `tests/unit/test_schemas.py`, `.env.example`, `README.md`.

**Verification:** `uv run pytest tests/unit/test_schemas.py -q`; invalid units, missing IDs, non-finite values, and unsupported schema versions are rejected; valid versioned samples round-trip to JSON.

### Milestone 2 — Persistence, migrations, and repositories

1. Define ORM interfaces/entities for session, sample, activity transition, suspected-fall event, simulation ground truth, and any minimal outbox/notification bookkeeping required by implementation.
2. Write repository boundary tests through public async methods before implementing repositories.
3. Implement async SQLAlchemy engine/session lifecycle and Alembic migrations; do not use `create_all` for application schema management.
4. Enforce unique sample identity and foreign-key cascade semantics for session deletion. Keep source and simulator labels separate from inference inputs.
5. Implement idempotent sample insert and transactional persistence of derived state/event updates.

**Files:** `src/fall_detection/models/`, `src/fall_detection/repositories/`, `src/fall_detection/database.py`, `alembic/`, `tests/integration/test_repositories.py`.

**Verification:** start disposable PostgreSQL; run Alembic upgrade; insert the same sample twice and observe one row; delete a real session and verify all session-owned data is gone; verify simulated ground truth is inaccessible from detector repository interfaces.

### Milestone 3 — Local container stack and broker security

1. Define the Compose service contracts for PostgreSQL, Mosquitto, migrations, API, worker, simulator, and frontend.
2. Configure Mosquitto with anonymous access disabled, dedicated credentials/ACLs, and a host port bound to `127.0.0.1`; allow container-to-container traffic on the Compose network.
3. Add a WebSocket listener only if required by later tools; the MVP browser does not connect to MQTT directly.
4. Keep secrets in `.env`, ignored by Git; commit only `.env.example` with placeholders.

**Files:** `compose.yaml`, `Dockerfile`, `.dockerignore`, `docker/mosquitto/mosquitto.conf`, `docker/mosquitto/acl.conf`, `.gitignore`, `scripts/` only for a reviewed auth helper.

**Verification:** `docker compose config` succeeds; broker rejects anonymous access and an invalid password; authorized simulator can publish while unauthorized publisher cannot; host listener is loopback-only; `git check-ignore .env` reports ignored.

### Milestone 4 — Deterministic simulator and explicit sessions

1. Define a public scenario interface and CLI options (`list`, `run`, `stop` or one-shot `run`; exact commands are frozen in contract review).
2. Implement reproducible scripted stationary, walking, running, and synthetic suspected-fall-like motion sequences using six-axis values at 50 Hz in real time.
3. Generate a new explicit simulated session and `boot_id`; publish telemetry with sequence and UTC timestamp; persist scenario ground truth separately.
4. Keep simulator truth out of the MQTT telemetry message and worker/detector APIs.

**Files:** `src/fall_detection/mqtt_simulation/{__init__.py,cli.py,scenarios.py,publisher.py}`, `configs/simulator.yaml`, `tests/unit/test_simulation.py`, `tests/integration/test_simulator_mqtt.py`.

**Verification:** fixed scenario + seed produces identical sample values and labels; sequence increases monotonically; measured cadence is 50 Hz within a documented tolerance; telemetry payload contains no scenario label; MQTT integration test receives all expected samples.

### Milestone 5 — Worker ingest, durable windows, and experimental baseline

1. Define the worker boundary: validate telemetry, persist idempotently, then make only persisted samples eligible for detection.
2. Write failing tests for duplicate samples, sequence gaps, session/device isolation, window completion, partial windows, and restart recovery.
3. Implement a simple non-overlapping 50-sample window baseline (one second at 50 Hz) only if Task 1 confirms this proposed default; no window crosses a session, boot, device, or sequence gap. Partial windows wait; do not interpolate missing samples.
4. Select explainable motion features/rules and initial thresholds against simulator fixtures; store all values in `configs/detector.yaml`, document their synthetic-only scope, and verify activity hysteresis plus suspected-fall cooldown. The classifier never accepts ground truth or outputs a numeric confidence score.
5. Persist activity only on state transitions and suspected falls as separate timestamped events; publish PostgreSQL notifications only after the transaction commits. Notification payloads contain event identifiers/types only, not sensor values.

**Files:** `src/fall_detection/mqtt_worker/`, `src/fall_detection/services/{ingest.py,windowing.py,detector.py}`, `src/fall_detection/repositories/`, `configs/detector.yaml`, `tests/unit/test_windowing.py`, `tests/unit/test_detector.py`, `tests/integration/test_worker.py`.

**Verification:** `uv run pytest tests/unit -q`; repeated MQTT delivery creates no duplicate sample or derived event; a gap discards/resets the current window; simulator ground-truth changes do not change detector outputs; only complete windows produce classification.

### Milestone 6 — Session lifecycle, stale detection, and retention

1. Define and test allowed transitions `running → completed` and `running → interrupted`; terminal sessions cannot restart.
2. Implement simulated-session automatic start/end and CLI start/stop for real sessions. Enforce at most one active session per device.
3. Mark display state stale after two seconds without telemetry. After 30 seconds without telemetry, mark an active session interrupted; make the 30-second value configurable. A resumed stream must not silently reopen a terminal session.
4. Implement daily cleanup for real sessions older than 30 days and a manual session-delete command. Delete session-owned samples, transitions, events, and labels transactionally; never expire simulated sessions.

**Files:** `src/fall_detection/services/{sessions.py,retention.py}`, `src/fall_detection/mqtt_simulation/cli.py`, `src/fall_detection/config.py`, `tests/unit/test_sessions.py`, `tests/integration/test_retention.py`.

**Verification:** injected clock tests cover 2s stale and 30s interruption boundaries; only one active session per device; dry-run cleanup reports target counts; real-session deletion removes all owned records; simulated sessions survive cleanup.

### Milestone 7 — FastAPI snapshot and WebSocket stream

1. Define a typed WebSocket event contract for initial snapshot, activity transition, suspected-fall event, heartbeat, and stale status.
2. Write API boundary tests for WebSocket authorization/local access, initial snapshot, reconnect snapshot, event delivery, and stale transitions.
3. Implement FastAPI lifespan resources and PostgreSQL `LISTEN/NOTIFY` subscription. Treat notifications as hints: on connect/reconnect read current durable state from PostgreSQL; after a notification, load the event/state from DB before forwarding.
4. Measure arrival-to-browser-feed latency and keep event payloads free of raw sensor data, ground truth, credentials, and personal identifiers.

**Files:** `src/fall_detection/api/{__init__.py,app.py,websocket.py}`, `src/fall_detection/schemas/derived.py`, `tests/integration/test_api_websocket.py`.

**Verification:** WebSocket test receives an initial current-state snapshot on first connection and reconnect; committed worker changes arrive without polling; dropped notifications do not corrupt the snapshot; simulated live state reaches the API in under one second under local test load.

### Milestone 8 — Minimal browser avatar

1. Scaffold `frontend/` with Vite and plain JavaScript; define a small API URL configuration without embedding MQTT credentials.
2. Create a non-identifying avatar from simple Three.js geometry or a permissively licensed local asset; do not download an unknown asset at build time.
3. Map backend states to simple stationary/walking/running animations and a visibly distinct suspected-fall event; render unknown/stale status after two seconds.
4. On WebSocket reconnect, replace local state from the server snapshot. Keep the first UI display-only: avatar, current activity, device/session connection, and recent suspected-fall events; no raw plots or session controls.

**Files:** `frontend/package.json`, `frontend/index.html`, `frontend/src/{main.js,avatar.js,live-state.js,style.css}`, `frontend/Dockerfile`, `tests/e2e/`.

**Verification:** `npm test`/frontend test command and `npm run build` pass; browser integration test confirms each backend state maps to the intended animation/status; disconnect renders stale/unknown by 2s; reconnect restores current state; no MQTT credentials appear in built assets.

### Milestone 9 — End-to-end acceptance and onboarding docs

1. Start the full stack with documented Compose commands and run a scripted scenario from the CLI.
2. Verify raw sample persistence, derived transitions/events, separate ground truth, WebSocket snapshot/reconnect, and avatar updates.
3. Verify under-one-second live update target during normal simulated operation and stale/interrupted timings using a controllable test clock rather than waiting 30 seconds in every test.
4. Document limitations, privacy/consent prerequisites, retention/manual deletion, supported development assumptions, and how to run simulator and tests.

**Files:** `README.md`, `docs/architecture.md`, `tests/e2e/test_full_demo.py`, `compose.yaml`.

**Verification:** one documented clean-start command starts DB, broker, migrations, API, worker, frontend; one CLI command runs the demo; full E2E assertions pass; documentation clearly says synthetic tests do not establish real-world accuracy.

### Milestone 10 — ESP32 hardware (later, separate plan)

- Add `firmware/` only when beginning hardware work; do not include an empty directory in the MVP.
- Use ESP32 + MPU6050 at the consistent belt position/orientation, record sensor axis directions, and run a brief stationary baseline check before each session.
- First acceptance is connection, authentication, timestamp/sample quality, sequence/gap behavior, and persistence using the same telemetry contract—not fall accuracy.
- Revisit broker network binding and per-device credentials before allowing the ESP32 to connect from the LAN.

### Milestone 11 — Omniverse learning and Kit/USD integration (later, separate plan)

- Alongside the MVP, learn OpenUSD stage/prims/transforms/layers/references with the official course and tutorials below; author and inspect USD data without requiring the Kit viewport.
- After the browser MVP and RTX environment are available, build a small Kit extension that consumes the same backend-derived WebSocket contract and uses a separate USD scene/avatar. Do not add another classifier or direct broker credentials to Kit.
- Verify the current supported OS, NVIDIA RTX GPU, driver, and Kit install instructions on NVIDIA sources before choosing a remote workstation or installing anything. Do not promise supported viewport rendering on the Fedora/Intel laptop.

## Learning path and primary resources

### NVIDIA USD/Omniverse (start alongside backend work)

1. [NVIDIA Learn OpenUSD](https://docs.nvidia.com/learn-openusd/latest/index.html) — follow stage/prims/properties, schemas/transforms, composition/layers, references/variants, asset structure, and exchange pipelines.
2. [Official OpenUSD tutorials](https://openusd.org/26.11/tut_usd_tutorials.html) — start with Hello World, traversing a stage, transforms/animation, and references. Skip any viewer step that requires unsupported local rendering.
3. [NVIDIA OpenUSD developer resources](https://developer.nvidia.com/usd) — use as a curated index; Kit documentation access and current platform requirements must be verified in a browser before planning the RTX phase.

### Browser visualization

4. [Three.js manual](https://threejs.org/manual/) — start with installation, creating a scene, scene graph, materials/lights, and loading models. Use manual navigation for current page paths.
5. [MQTT.js](https://github.com/mqttjs/MQTT.js) — reference only if direct browser MQTT is reconsidered; MVP uses the backend WebSocket relay, so the frontend should not need MQTT.js.

### MQTT, backend, database

6. [Eclipse Mosquitto configuration manual](https://mosquitto.org/man/mosquitto-conf-5.html) — listener binding, WebSocket protocol option if later needed, anonymous access, and TLS/auth configuration.
7. [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/) — WebSocket endpoint and lifecycle patterns.
8. [SQLAlchemy asyncio](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html) and [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html) — async persistence and migration workflow.
9. [Pydantic documentation](https://docs.pydantic.dev/latest/) — strict versioned input schemas and validation.
10. [Docker Compose documentation](https://docs.docker.com/compose/) — local service orchestration, health checks, networks, and environment configuration.

### Hardware (later)

11. [Espressif ESP-IDF documentation](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/) — firmware, I²C, Wi-Fi, and MQTT integration starting points. Keep firmware changes in their own later plan.
12. [TDK InvenSense MPU-6050 product page](https://invensense.tdk.com/products/motion-tracking/6-axis/mpu-6050/) — confirm device data sheet, ranges, sensitivity, and operating limits from the current manufacturer materials before setting hardware configuration.

## Self-review checklist

- Scope coverage: simulator, MQTT broker, async persistence, rule-based detector, session lifecycle, retention, FastAPI/WebSocket, browser avatar, Docker Compose, security, acceptance checks, and later firmware/Omniverse paths each have a milestone.
- No code is to be removed before an exact-path review and explicit approval; user pre-existing changes are protected.
- No real-world fall-detection accuracy claim, emergency notification, multi-device UX, direct browser MQTT access, or full-body pose reconstruction is included.
- No detector threshold or Kit hardware capability is silently treated as validated; the detector parameters are synthetic-only, and Kit hardware requirements must be rechecked before its later phase.
