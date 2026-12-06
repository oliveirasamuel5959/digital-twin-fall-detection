# Fall-Detection Digital Twin

A local, containerised pipeline that carries six-axis motion telemetry (acceleration and angular velocity) over MQTT into a Python worker, persists every sample in PostgreSQL, scores fixed-size windows with a fall detector, and publishes the results back over MQTT. A 3D avatar mirrors the wearer (still, walking, running, fallen) and Grafana shows the readings and predictions. Telemetry comes from a deterministic **simulator**, a **recorded CSV**, or a live **iPhone running Phyphox** worn at the waist.

> Predictions are model outputs, not confirmed falls. The worker runs a demo detector by default and the trained LSTM in real mode; the model file itself lives in the `fall-anomaly-detection` repository (see [Real mode](docs/guides/03-real-mode-lstm.md)).

[![Live demo: the avatar walks and runs with an iPhone worn at the waist, then falls when the LSTM flags a fall; Grafana shows the readings](docs/media/avatar-fall-demo.gif)](docs/media/avatar-fall-demo.mp4)

*Live iPhone run at 25 Hz in real mode: Grafana on the left, the avatar on the right. Click for the full 2-minute recording.*

## Contents

- [Architecture](#architecture)
- [Wearing the phone](#wearing-the-phone)
- [Quickstart](#quickstart)
- [Documentation](#documentation)
- [Status](#status)
- [Repository layout](#repository-layout)
- [Data model](#data-model)
- [Limitations](#limitations)

## Architecture

<p align="center">
  <a href="docs/architecture/architecture.drawio.svg"><img src="docs/architecture/architecture.drawio.svg" alt="End-to-end architecture. On the Wi-Fi LAN, the iPhone runs Phyphox. On the host, the browser opens the avatar UI on 127.0.0.1:8090 and Grafana on 127.0.0.1:3000, uv run processes such as the CSV replay publish to the broker on port 1883, and the LSTM model folder is mounted read-only. Inside Docker Compose, the Phyphox producer and simulator publish telemetry to Mosquitto; the worker ingests, windows, scores and stores it in PostgreSQL (tables telemetry_sample, prediction, outbox_message) and publishes inference through an outbox; Grafana reads PostgreSQL; the bridge streams twin state to the avatar over SSE and announces fall alerts on a retained topic. Behind the fiware profile, the context service publishes the twin's context as IoT Agent JSON measures; the IoT Agent (127.0.0.1:4041) updates Orion (127.0.0.1:1026, stored in MongoDB), and three subscriptions feed Cygnus, which writes schema falldetection in PostgreSQL. Named volumes hold broker, database and Grafana data." width="100%"></a>
</p>

<p align="center">
  <b>View full screen:</b> <a href="https://viewer.diagrams.net/?lightbox=1&nav=1&layers=1&highlight=0000ff&title=architecture.drawio#Uhttps%3A%2F%2Fraw.githubusercontent.com%2Foliveirasamuel5959%2Fdigital-twin-fall-detection%2Fmain%2Fdocs%2Farchitecture%2Farchitecture.drawio">interactive viewer</a> (zoom and pan) · <a href="docs/architecture/architecture.drawio.svg">SVG</a> (animated)
</p>

What runs where: the phone is on the Wi-Fi LAN; the browser, `uv run` tools and the model file are on the host; everything else runs in Docker Compose. Blue badges are the ports Compose publishes on the host: Grafana, the avatar, Orion and the IoT Agent only on `127.0.0.1`; the broker and database on all interfaces, so host tools (and, on a trusted LAN, other machines) can reach them. Source: [docs/architecture/architecture.drawio](docs/architecture/architecture.drawio) (also embedded in the SVG, so either file opens in draw.io). Regenerate with `scripts/export-architecture.sh`.

What the worker does with each telemetry message (`src/digitaltwin/worker.py`):

1. Validates the topic and payload against `TelemetrySample` and checks that the payload's `device_id` matches the topic (`src/digitaltwin/ingest.py`). Invalid messages are logged and dropped.
2. Inserts the sample idempotently, keyed by `(device_id, boot_id, seq)`, so QoS 1 redelivery creates no duplicates.
3. Builds complete windows per device and boot, sized and strided by the detector: demo mode uses non-overlapping windows of `DIGITALTWIN_WINDOW_SIZE` samples (default 100); real mode uses 600-sample windows starting every 100 samples. A window never spans a sequence gap or a boot change (`src/digitaltwin/windowing.py`).
4. Scores each new window and stores the prediction together with an outbox row in one transaction.
5. Publishes pending outbox rows at QoS 1 and marks them delivered. Failed publishes stay pending for retry.

On startup the worker first scores any complete windows already in the database, so a restart loses nothing.

The **bridge** (`digitaltwin-bridge`) subscribes to every device's telemetry and inference, estimates the activity from about 2 s of motion ([ADR 0002](docs/adr/0002-avatar-activity-heuristic.md)), raises a fall alert on a fall prediction, and streams the twin's state to the browser over Server-Sent Events. The avatar UI (`frontend/`, React and three.js) is served by the bridge on <http://127.0.0.1:8090>.

With `--profile fiware`, the **context** service mirrors each configured device's presence, its wearer's activity, the latest prediction and the fall alert into Orion through IoT Agent JSON. Cygnus records their history in PostgreSQL schema `falldetection`, shown on the *Context History (FIWARE)* dashboard. Raw telemetry never enters Orion ([ADR 0003](docs/adr/0003-fiware-context-layer-beside-the-pipeline.md)).

| Service | Role | Starts with |
|---|---|---|
| `mosquitto` | MQTT broker; password and ACL authentication on port 1883 | `up` |
| `postgres` | PostgreSQL 16 | `up` |
| `migrate`, `grafana-db-setup` | One-shot: schema migrations, read-only `grafana_reader` role | `up` |
| `worker` | `digitaltwin-worker`: ingest, windowing, detector, outbox | `up` |
| `grafana` | Grafana 11.6 on `127.0.0.1:3000`, datasource and dashboard provisioned | `up` |
| `bridge` | `digitaltwin-bridge`: avatar UI and its API on `127.0.0.1:8090` | `up` |
| `simulator` | `digitaltwin-simulate`: a finite run, then exits | `--profile simulator` |
| `phyphox-producer` | `digitaltwin-phyphox`: polls the phone until stopped | `--profile phyphox` |
| `mongo-db` | MongoDB 6.0, Orion's and the IoT Agent's store | `--profile fiware` |
| `orion` | FIWARE Orion 4.1.0 context broker on `127.0.0.1:1026` | `--profile fiware` |
| `iot-agent` | IoT Agent JSON 3.7.0, MQTT measures → Orion, admin API on `127.0.0.1:4041` | `--profile fiware` |
| `cygnus` | Cygnus 3.11.0, Orion notifications → PostgreSQL schema `falldetection` | `--profile fiware` |
| `fiware-provision` | One-shot: IoT Agent service group and devices, initial entities, Cygnus subscriptions | `--profile fiware` |
| `context` | `digitaltwin-context`: twin context → IoT Agent JSON measures, only on change | `--profile fiware` |

## Wearing the phone

![Phone axes and wear position: upside down at the front of the waist, screen facing out](docs/media/phone-axes-waist.svg)

Clip the phone **upside down at the front of the waist, screen facing out**. At rest Phyphox then reads gravity on −Y (accY ≈ −9.8 m/s²); the LSTM rotates each window −π about z, which turns this placement into an upright phone's readings. Turn Auto-Lock off and keep Phyphox in the foreground. Details: [Live data from an iPhone](docs/guides/04-phyphox-live.md).

## Quickstart

Needs Docker with Compose v2; [`uv`](https://docs.astral.sh/uv/) for the replay and tests.

```bash
cp .env.example .env                 # then replace every replace-with-… placeholder
scripts/gen-mosquitto-auth.sh        # broker accounts (overwrites docker/mosquitto/passwd)
docker compose up -d --build         # wait for "subscribed to ..." in: docker compose logs -f worker
docker compose --profile simulator run --rm simulator \
  digitaltwin-simulate --start-utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```

Then open the avatar at <http://127.0.0.1:8090> and Grafana at <http://127.0.0.1:3000> (user `admin`, dashboard **Fall Detection Observability**). Stop with `docker compose down` (add `-v` to delete the data).

| Next | Guide |
|---|---|
| Setup in detail, Compose services, Grafana password reset | [1. Setup and containers](docs/guides/01-setup-and-containers.md) |
| Simulator runs and checking the results | [2. Demo mode](docs/guides/02-demo-mode.md) |
| The trained LSTM, replaying a recorded CSV | [3. Real mode](docs/guides/03-real-mode-lstm.md) |
| A live iPhone with Phyphox | [4. Phyphox live](docs/guides/04-phyphox-live.md) |
| Topics, ACL, watching MQTT traffic | [5. MQTT and debugging](docs/guides/05-mqtt-and-debugging.md) |
| Running on the host, configuration, tests | [6. Development and tests](docs/guides/06-development-and-tests.md) |
| Orion, IoT Agent JSON and Cygnus behind `--profile fiware` | [7. FIWARE context layer](docs/guides/07-fiware-context.md) |

## Documentation

- [docs/guides/](docs/guides/README.md): how to run everything
- [docs/phyphox.md](docs/phyphox.md): full iPhone/Phyphox reference
- [spec/](spec/README.md): product scope and phase specifications, including the end-to-end acceptance matrix ([spec/06](spec/06-end-to-end-verification.md)) and the avatar ([spec/07](spec/07-digital-twin-avatar.md))
- [docs/adr/](docs/adr/): architecture decisions: live LSTM inference parity, the avatar's activity heuristic, the FIWARE context layer
- [docs/fiware/requests.http](docs/fiware/requests.http): FIWARE inspection requests (entities, IoT devices, subscriptions)
- [CONTEXT.md](CONTEXT.md): domain vocabulary (device, boot, inference window, prediction, outbox…)
- [data_flow.md](data_flow.md) and [state_machines.md](state_machines.md): data movement and lifecycle states
- [docs/bench/](docs/bench/): live iPhone bench notes; `docs/research/`, `docs/superpowers/`: research notes, design specs and plans

## Status

| Part | State |
|---|---|
| Telemetry/inference contracts, topics | Implemented (`src/digitaltwin/schemas/`, `src/digitaltwin/topics.py`) |
| Deterministic simulator, CSV replay | Implemented (`digitaltwin-simulate`, `digitaltwin-replay`) |
| Worker: ingest, windowing, detector, outbox publishing | Implemented (`digitaltwin-worker`) |
| Detector | `demo-v1` by default; `DIGITALTWIN_MODEL_MODE=real` runs the Keras LSTM `base-w-600` (`lstm-base-w600-e19`) from the `fall-anomaly-detection` repository |
| Grafana dashboard | Implemented, provisioned automatically |
| Digital-twin avatar | Implemented (`digitaltwin-bridge` + `frontend/`); see [spec/07](spec/07-digital-twin-avatar.md) |
| Phyphox iPhone producer | Implemented; live on an iPhone at a fixed 25 Hz. Detection quality not yet benched ([bench notes](docs/bench/phyphox-live-lstm-2026-12-05.md)) |
| `fall_detection` prototype package | Schemas, ORM models, repositories and YAML config only; no runnable service yet |
| ESP32/MPU6050 firmware | Deferred |
| FIWARE context layer | Implemented behind `--profile fiware`: Orion, IoT Agent JSON, Cygnus → PostgreSQL ([spec/08](spec/08-fiware-context.md), [ADR 0003](docs/adr/0003-fiware-context-layer-beside-the-pipeline.md)) |

## Repository layout

```text
src/digitaltwin/          runtime package
  schemas/                TelemetrySample, InferenceResult (Pydantic contracts)
  models/, db/            SQLAlchemy models: telemetry_sample, prediction, outbox_message
  repositories/           sample and inference persistence
  simulator/              deterministic generator + CLI
  producers/              Phyphox HTTP → MQTT producer, 25 Hz resampler
  bridge/                 avatar bridge: activity estimate, fall alerts, SSE API
  context/                FIWARE context service and provisioning (spec/08)
  worker.py, windowing.py, detectors.py, lstm_detector.py, ingest.py, publisher.py, replay.py, export.py
frontend/                 avatar UI (Vite, React, react-three-fiber)
src/fall_detection/       prototype persistence package (sessions, derived events, ground truth)
alembic/                  migrations (0001 runtime tables, 0002 prototype tables)
configs/                  non-secret YAML defaults, the FIWARE device map (context.yaml)
docker/                   Mosquitto config and ACL, Grafana reader-role SQL, bridge image
grafana/                  datasource and dashboard provisioning
scripts/                  gen-mosquitto-auth.sh, export-architecture.sh
spec/                     phase specifications 00–08
tests/                    unit and PostgreSQL-backed tests
docs/                     guides, architecture diagram, media, ADRs, research notes, design specs and plans
```

## Data model

Created by `alembic/versions/0001_initial.py`:

| Table | Content | Key |
|---|---|---|
| `telemetry_sample` | one row per accepted sample: `event_time`, `received_at`, `accel_x/y/z` (m/s²), `gyro_x/y/z` (rad/s), `schema_version` | `(device_id, boot_id, seq)` |
| `prediction` | one row per scored window: sequence and UTC bounds, `label`, `score`, `model_version`, `mode`, `created_at` | `prediction_id` |
| `outbox_message` | pending MQTT publication of a prediction: `topic`, `payload`, `state` (`pending`/`delivered`/`failed`), attempts, last error | `id` |

`alembic/versions/0002_fall_detection_schema.py` adds the prototype's `fall_*` tables, which the current runtime does not write to. Grafana's `grafana_reader` role can `SELECT` only `telemetry_sample` and `prediction`, plus the FIWARE context history: schema `falldetection` is owned by the `cygnus` role, which writes one table per entity type there (`device`, `person`, `fallalert`), and `grafana_reader` may read whatever it creates.

## Limitations

- **The LSTM sees data unlike its training data.** It was trained on SisFall at 200 Hz with a scaler that was not saved; live telemetry arrives at 25–50 Hz and each window is standardized on its own. Live predictions resemble the offline script's results but do not match them window for window. Predictions are never confirmed falls. See [ADR 0001](docs/adr/0001-live-lstm-inference-parity.md).
- **Development security only.** MQTT is plaintext on the LAN (no TLS), and Phyphox Remote Access is unauthenticated HTTP. Use a trusted private network and development passwords, and no real-person data without consent.
- **No retention policy.** All samples and predictions are kept.
- **Live detection quality not yet benched.** The iPhone data path is verified; the spec/05 *Done when* criteria are not ([bench notes](docs/bench/phyphox-live-lstm-2026-12-05.md)).

## License

[MIT](LICENSE)
