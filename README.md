# Fall-Detection Digital Twin

A local, containerised pipeline that carries six-axis motion telemetry (acceleration and angular velocity) over MQTT into a Python worker, persists every sample in PostgreSQL, scores fixed-size windows with a fall detector, publishes the results back over MQTT, and shows readings and predictions in Grafana. Telemetry comes from a deterministic **simulator** or from a live **iPhone running Phyphox**.

> Predictions are model outputs, not confirmed falls. The worker runs a demo detector by default and the trained LSTM in real mode; the model file itself lives in the `fall-anomaly-detection` repository (see [Real mode](#real-mode-the-lstm-detector)).

## Contents

- [Status](#status)
- [Architecture](#architecture)
- [Repository layout](#repository-layout)
- [Prerequisites](#prerequisites)
- [Run the full pipeline](#run-the-full-pipeline)
  - [Watch MQTT traffic](#watch-mqtt-traffic)
  - [Test a topic subscription](#test-a-topic-subscription)
- [Real mode: the LSTM detector](#real-mode-the-lstm-detector)
- [Live data from an iPhone (Phyphox)](#live-data-from-an-iphone-phyphox)
- [Run components on the host](#run-components-on-the-host)
- [Configuration](#configuration)
- [MQTT topics and broker permissions](#mqtt-topics-and-broker-permissions)
- [Data model](#data-model)
- [Tests and checks](#tests-and-checks)
- [Further documentation](#further-documentation)
- [Limitations](#limitations)

## Status

| Part | State |
|---|---|
| Telemetry/inference contracts, topics | Implemented (`src/digitaltwin/schemas/`, `src/digitaltwin/topics.py`) |
| Deterministic simulator | Implemented (`digitaltwin-simulate`) |
| Worker: ingest, windowing, detector, outbox publishing | Implemented (`digitaltwin-worker`) |
| Detector | `demo-v1` by default; `DIGITALTWIN_MODEL_MODE=real` runs the Keras LSTM `base-w-600` (`lstm-base-w600-e19`) from the `fall-anomaly-detection` repository |
| Grafana dashboard | Implemented, provisioned automatically |
| Digital-twin avatar | Implemented (`digitaltwin-bridge` + `frontend/`): a 3D avatar that walks with the wearer and falls on a fall alert; see [spec/07](spec/07-digital-twin-avatar.md) |
| Phyphox iPhone producer | Implemented and unit-tested (`digitaltwin-phyphox`); **live iPhone verification pending** |
| `fall_detection` prototype package | Schemas, ORM models, repositories and YAML config only; no runnable service yet |
| ESP32/MPU6050 firmware | Deferred |
| FIWARE / Orion / Cygnus | Out of scope for this runtime |

## Architecture

```mermaid
flowchart LR
  sim["Simulator<br/>digitaltwin-simulate"] -->|"TelemetrySample JSON, QoS 1"| broker
  phone["iPhone Phyphox<br/>Remote Access"] -->|"HTTP GET /get"| producer["Phyphox producer<br/>digitaltwin-phyphox"]
  producer -->|"TelemetrySample JSON, QoS 1"| broker["Mosquitto<br/>fall/v1/devices/{id}/telemetry"]
  broker --> worker["Worker<br/>digitaltwin-worker"]
  worker -->|"samples, predictions, outbox"| db[("PostgreSQL")]
  worker -->|"InferenceResult JSON, QoS 1"| inf["Mosquitto<br/>fall/v1/devices/{id}/inference"]
  db -->|"read-only grafana_reader"| grafana["Grafana<br/>127.0.0.1:3000"]
```

What the worker does with each telemetry message (`src/digitaltwin/worker.py`):

1. Validates the topic and payload against `TelemetrySample` and checks that the payload's `device_id` matches the topic (`src/digitaltwin/ingest.py`). Invalid messages are logged and dropped.
2. Inserts the sample idempotently, keyed by `(device_id, boot_id, seq)`, so QoS 1 redelivery creates no duplicates.
3. Builds complete windows per device and boot, sized and strided by the detector: demo mode uses non-overlapping windows of `DIGITALTWIN_WINDOW_SIZE` samples (default 100); real mode uses 600-sample windows starting every 100 samples. A window never spans a sequence gap or a boot change (`src/digitaltwin/windowing.py`).
4. Scores each new window and stores the prediction together with an outbox row in one transaction.
5. Publishes pending outbox rows at QoS 1 and marks them delivered. Failed publishes stay pending for retry.

On startup the worker first scores any complete windows already in the database, so a restart loses nothing. The demo detector (`src/digitaltwin/detectors.py`) scores a window by its peak angular-velocity magnitude divided by √3, capped at 1, and labels it a fall when the score is at least 0.5. It exists only to exercise the data path.

### Compose services

| Service | Role | Starts with |
|---|---|---|
| `mosquitto` | MQTT broker; password and ACL authentication on port 1883 | `up` |
| `postgres` | PostgreSQL 16 | `up` |
| `migrate` | One-shot `alembic upgrade head` | `up` |
| `grafana-db-setup` | One-shot: creates the read-only `grafana_reader` role | `up` |
| `worker` | `digitaltwin-worker` | `up` |
| `grafana` | Grafana 11.6 bound to `127.0.0.1:3000`, datasource and dashboard provisioned | `up` |
| `bridge` | `digitaltwin-bridge`: the avatar UI and its API on `127.0.0.1:8090` | `up` |
| `simulator` | `digitaltwin-simulate`: a finite run, then exits | `--profile simulator` |
| `phyphox-producer` | `digitaltwin-phyphox`: polls the phone until stopped | `--profile phyphox` |

## Repository layout

```text
src/digitaltwin/          runtime package
  schemas/                TelemetrySample, InferenceResult (Pydantic contracts)
  models/, db/            SQLAlchemy models: telemetry_sample, prediction, outbox_message
  repositories/           sample and inference persistence
  simulator/              deterministic generator + CLI
  producers/phyphox.py    Phyphox HTTP → MQTT producer
  bridge/                 avatar bridge: activity estimate, fall alerts, SSE API
  worker.py, windowing.py, detectors.py, ingest.py, publisher.py, topics.py, config.py
frontend/                 avatar UI (Vite, React, react-three-fiber)
src/fall_detection/       prototype persistence package (sessions, derived events, ground truth)
alembic/                  migrations (0001 runtime tables, 0002 prototype tables)
configs/                  non-secret YAML defaults for the fall_detection prototype
docker/                   Mosquitto config and ACL, Grafana reader-role SQL, bridge image
grafana/                  datasource and dashboard provisioning
scripts/                  gen-mosquitto-auth.sh (broker password file)
spec/                     phase specifications 00–07
tests/                    unit and PostgreSQL-backed tests
docs/                     guides, research notes, design specs and plans
```

## Prerequisites

- Docker with Docker Compose v2
- Python 3.13 and [`uv`](https://docs.astral.sh/uv/), for tests and for running components on the host
- For live data: an iPhone with Phyphox, on the same trusted private network as this computer

## Run the full pipeline

These steps run everything in Compose and drive it with the simulator.

### 1. Create the local environment file

```bash
cp .env.example .env
```

Edit `.env` in your editor and replace every `replace-with-…` placeholder, at least `GRAFANA_ADMIN_PASSWORD` and `GRAFANA_DB_PASSWORD`, plus `PHYPHOX_MQTT_PASSWORD` if you will use the iPhone. `.env` is git-ignored; never commit it. The development defaults for the worker and demo-device MQTT passwords work as they are, but they are not secrets.

### 2. Generate the broker password file

```bash
scripts/gen-mosquitto-auth.sh
```

This runs `mosquitto_passwd` in the `eclipse-mosquitto:2` image and writes `docker/mosquitto/passwd` (git-ignored) with three accounts: `worker`, `demo-esp32-01` and `phyphox-iphone-01`. It **overwrites** the file each time. Run it again whenever you change MQTT credentials in `.env`, then `docker compose restart mosquitto`.

### 3. Start the stack

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f worker      # expect "subscribed to fall/v1/devices/+/telemetry"
```

`migrate` and `grafana-db-setup` run once and exit; the other four services stay up.

### 4. Publish simulated telemetry

```bash
docker compose --profile simulator run --rm simulator \
  digitaltwin-simulate --start-utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```

By default the simulator publishes 300 samples at 50 Hz as device `demo-esp32-01`: 3 windows of 100 samples, under a fresh random `boot_id`. Every third window, starting with the first, is generated as fall-like motion. Those ground-truth labels are printed to stderr and never sent over MQTT. `--start-utc` stamps the samples with the current time. Without it they start at the fixed `2026-01-15T12:00:00Z`, which keeps runs reproducible but falls outside Grafana's default "last 6 hours" view.

Other options (`--seed`, `--n-windows`, `--window-size`, `--fall-every-n-windows`, `--boot-id`, `--labels-out`, …) are listed by `digitaltwin-simulate --help`. The Compose service also reads the `SIM_*` values from `.env`.

### 5. Check the results

PostgreSQL:

```bash
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
  SELECT device_id, boot_id, count(*) AS samples, min(seq), max(seq)
  FROM telemetry_sample GROUP BY device_id, boot_id;"'

docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
  SELECT p.device_id, p.window_start_seq, p.window_end_seq, p.label, round(p.score::numeric, 3) AS score,
         p.mode, o.state AS outbox
  FROM prediction p JOIN outbox_message o USING (prediction_id)
  ORDER BY p.window_end_utc DESC LIMIT 10;"'
```

Avatar: open <http://127.0.0.1:8090>. It follows the most recently active device, stands still, walks or runs with it, and falls and stays down on a fall prediction until you press **Acknowledge** ([spec/07](spec/07-digital-twin-avatar.md)).

A default simulator run gives 300 samples and 3 predictions, all with `mode = demo` and `outbox = delivered`.

Grafana: open <http://127.0.0.1:3000>, sign in as `admin` with your `GRAFANA_ADMIN_PASSWORD`, open **Fall Detection Observability**, pick the device in the **device** selector, and set the time range to cover the run. The panels show the accelerometer (m/s²) and gyroscope (rad/s) with red **Fall detected** regions for windows the LSTM predicted as falls (overlapping windows stack darker), color-coded cards for the sample count, duration and measured sampling rate of the selected range, prediction scores and a prediction table. The dashboard refreshes every 5 s.

Grafana applies `GRAFANA_ADMIN_PASSWORD` only when its data volume is first created. If the password in `.env` changed afterwards, or was changed in the UI, sign-in fails. To set it back to the `.env` value without putting it on the command line:

```bash
set -a; . ./.env; set +a
printf '%s\n' "$GRAFANA_ADMIN_PASSWORD" \
  | docker compose exec -T grafana grafana cli admin reset-admin-password --password-from-stdin
```

### Watch MQTT traffic

The broker rejects anonymous clients, so a subscriber needs an account the ACL allows. These commands run `mosquitto_sub` inside the broker container. They pass credentials from `.env` by variable name, so the password never appears on the host's command line.

Inference results for the demo device (`demo-esp32-01` may read only its own inference topic). Start this first, then run the simulator in another terminal:

```bash
set -a; . ./.env; set +a
export MQTT_USER="$SIMULATOR_MQTT_USERNAME" MQTT_PASS="$SIMULATOR_MQTT_PASSWORD"
docker compose exec -T -e MQTT_USER -e MQTT_PASS mosquitto sh -c \
  'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$MQTT_USER" -P "$MQTT_PASS" -t "fall/v1/devices/$MQTT_USER/inference" -v -C 3'
```

`-C 3` exits after three messages, one per window of a default run. Results are not retained, so only predictions made while the subscriber runs appear.

All telemetry (only the `worker` account may read it; add `-C 5` to stop after five messages):

```bash
set -a; . ./.env; set +a
export MQTT_USER="$WORKER_MQTT_USERNAME" MQTT_PASS="$WORKER_MQTT_PASSWORD"
docker compose exec -T -e MQTT_USER -e MQTT_PASS mosquitto sh -c \
  'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$MQTT_USER" -P "$MQTT_PASS" -t "fall/v1/devices/+/telemetry" -v'
```

Press **Ctrl-C** to stop.

### Test a topic subscription

Use this to check that readings reach the broker, for example from the iPhone. It opens `mosquitto_sub` in the running broker container with `docker exec -it`, logged in as `worker`, the account that may read telemetry:

```bash
set -a; . ./.env; set +a
export MQTT_USER="$WORKER_MQTT_USERNAME" MQTT_PASS="$WORKER_MQTT_PASSWORD"
docker exec -it -e MQTT_USER -e MQTT_PASS digitaltwin-mosquitto-1 sh -c \
  'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$MQTT_USER" -P "$MQTT_PASS" -t "fall/v1/devices/phyphox-iphone-01/telemetry" -v'
```

Each line shows the topic followed by a JSON sample with `device_id`, `boot_id`, `seq`, `ts_utc`, `accel` and `gyro`. Press **Ctrl-C** to stop.

| To | Change |
|---|---|
| Read the simulator instead | use the topic `fall/v1/devices/demo-esp32-01/telemetry` |
| Read every device | use the topic `fall/v1/devices/+/telemetry` |
| Stop after five messages | add `-C 5` after `-v` |
| Give up after 10 seconds | add `-W 10` after `-v` |

If nothing appears, check that a producer is publishing: for the iPhone, the experiment must be running and `docker compose logs -f phyphox-producer` should show successful polls. A topic the account may not read also stays silent, without an error. `worker` cannot read inference topics; see [MQTT topics and broker permissions](#mqtt-topics-and-broker-permissions).

### Stop or reset

```bash
docker compose down        # stop, keep data
docker compose down -v     # stop and delete broker, database and Grafana volumes
```

## Real mode: the LSTM detector

Real mode runs the trained Keras LSTM `base-w-600` (input 600 × `[AccX, AccY, AccZ, GyroX, GyroY, GyroZ]`, softmax `[Fall, Normal]`) instead of the demo detector. Each 600-sample window, a new one every 100 samples, is rotated −π about z and standardized on its own before scoring; `score` is P(fall) and `label` is the argmax. Why this differs from the training setup (200 Hz, a saved scaler) is recorded in [docs/adr/0001](docs/adr/0001-live-lstm-inference-parity.md).

### 1. Get the model

The model is not stored in this repository. Clone `fall-anomaly-detection` next to it, so this file exists:

```
../fall-anomaly-detection/models/base-w-600/lstm-epoch_19_valloss_0.2680_valacc_0.8901.h5
```

The worker mounts that folder read-only at `/models` and never writes to the file. To use another location, set `DIGITALTWIN_MODEL_DIR` (host folder) and `DIGITALTWIN_MODEL_FILE` (file name in it) in `.env`.

### 2. Switch the worker to real mode

Set the mode in `.env`, so every later `docker compose up` keeps it:

```bash
DIGITALTWIN_MODEL_MODE=real
```

Then rebuild and restart the worker (the rest of the stack from [Run the full pipeline](#run-the-full-pipeline) must be up):

```bash
docker compose up -d --build worker
docker compose logs -f worker   # Ctrl-C once "subscribed to ..." appears
```

The logs should show:

```
detector lstm-base-w600-e19: window 600 samples, stride 100
recovered N new inference windows
subscribed to fall/v1/devices/+/telemetry
```

The worker image includes TensorFlow (the `lstm` extra, about 3 GB). The first build downloads it and can take from a few minutes to over 20 on a slow connection; later code changes rebuild in about a minute.

On startup the worker first scores every stored window that has no LSTM prediction yet, about 0.03 s each, and only then subscribes to MQTT. Telemetry published before `subscribed` appears is dropped by the broker, so wait for that line before sending data.

### 3. Send telemetry

Replay a recorded CSV (`timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ`, epoch seconds, m/s², rad/s) as live telemetry from `demo-esp32-01`. It uses the recording's own timing, a fresh boot ID, and timestamps starting now:

```bash
set -a; . ./.env; set +a   # broker address and the device's MQTT password
uv run digitaltwin-replay ../fall-anomaly-detection/sensor_output/sensor_data_fall_6.csv
```

It prints `replaying 3308 samples as demo-esp32-01 ... over 125.8s` and then `done`. Options: `--speed 4` plays four times faster (timestamps keep the original spacing, so part of the run is briefly in the future); `--device-id` and `--password-env` publish as another device; `--help` lists them all.

Live data from the phone ([below](#live-data-from-an-iphone-phyphox)) or the simulator is scored the same way.

The first prediction arrives when a boot has 600 samples (about 23 s at 26 Hz, 12 s at 50 Hz); after that, one every 100 samples. A sequence gap or a new boot starts the count again.

To send live phone data instead, run the Phyphox producer ([docs/phyphox.md](docs/phyphox.md#live-lstm-inference)). `uv run digitaltwin-export <file.csv>` writes a stored boot back out in the same CSV format.

### 4. See the results

**Grafana:** open <http://127.0.0.1:3000>, then **Fall Detection Observability**. Pick the device in **device** and set the time range to cover the run (**Last 5 minutes** while replaying). The accelerometer and gyroscope panels show a red **Fall detected** region for each window predicted as a fall; overlapping fall windows stack darker. Three cards show the selected range's **Samples** (green from 600, one LSTM window), **Duration** and **Sampling rate** (green from 24 Hz, orange from 15 Hz, red below). The dashboard refreshes every 5 s. If a new device is missing from the list, reload the page.

**MQTT:** watch predictions as they are published:

```bash
set -a; . ./.env; set +a
docker compose exec mosquitto mosquitto_sub -u demo-esp32-01 -P "$SIMULATOR_MQTT_PASSWORD" \
  -t 'fall/v1/devices/demo-esp32-01/inference' -v
```

**PostgreSQL:** list the LSTM predictions:

```bash
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
  SELECT device_id, window_start_seq, window_end_seq, window_end_utc, label, round(score::numeric, 3) AS p_fall
  FROM prediction WHERE model_version = '"'"'lstm-base-w600-e19'"'"'
  ORDER BY window_end_utc DESC LIMIT 20;"'
```

The full `sensor_data_fall_6.csv` replay gives 28 windows, 4 of them predicted as falls.

### Back to demo mode, or running on the host

Set `DIGITALTWIN_MODEL_MODE=demo` in `.env` and run `docker compose up -d worker`. Predictions from both detectors stay in the database, told apart by `model_version`.

To run the worker on the host in real mode instead of in Docker:

```bash
uv sync --extra lstm
DIGITALTWIN_MODEL_MODE=real \
DIGITALTWIN_MODEL_PATH=../fall-anomaly-detection/models/base-w-600/lstm-epoch_19_valloss_0.2680_valacc_0.8901.h5 \
uv run digitaltwin-worker
```

## Live data from an iPhone (Phyphox)

The `phyphox-producer` service reads every new accelerometer and gyroscope reading from Phyphox Remote Access on the phone (`/get` with per-sensor time thresholds, every 100 ms), aligns them on a fixed 25 Hz grid and publishes each grid point as a `TelemetrySample` for device `phyphox-iphone-01`. After setting `PHYPHOX_BASE_URL` and `PHYPHOX_MQTT_PASSWORD` in `.env` and regenerating the password file (step 2):

```bash
docker compose --profile phyphox up -d phyphox-producer
docker compose logs -f phyphox-producer
```

Timestamps are the phone's sensor time anchored to the host clock, and network stalls lose no data: the next poll catches up. **[docs/phyphox.md](docs/phyphox.md)** is the full guide: phone setup, settings, data semantics, checks and troubleshooting. Phyphox Remote Access is unauthenticated HTTP; use a trusted private network only.

## Run components on the host

Useful while developing. The infrastructure stays in Compose.

```bash
uv sync
docker compose up -d mosquitto postgres migrate
docker compose stop worker            # if the Compose worker is running, avoid two consumers
uv run digitaltwin-worker             # reads DIGITALTWIN_* from .env (localhost defaults)
```

In a second terminal, the simulator connects as its device ID, so it needs that device's password instead of the worker's:

```bash
set -a; . ./.env; set +a
DIGITALTWIN_MQTT_PASSWORD="$SIMULATOR_MQTT_PASSWORD" uv run digitaltwin-simulate \
  --start-utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```

The Phyphox producer runs on the host with `uv run digitaltwin-phyphox`. It reads `PHYPHOX_*` from `.env` and connects to `localhost:1883`.

Migrations can also be applied from the host with `uv run alembic upgrade head`, which uses `DIGITALTWIN_DATABASE_URL`.

## Configuration

All settings come from environment variables, optionally loaded from `.env`. [.env.example](.env.example) documents every variable.

| Prefix | Read by | Covers |
|---|---|---|
| *(none)* | Compose, `scripts/gen-mosquitto-auth.sh` | ports, broker accounts, Postgres bootstrap, Grafana passwords |
| `DIGITALTWIN_` | `src/digitaltwin/config.py` | worker MQTT and database connection, `MODEL_MODE` (`demo`/`real`), `WINDOW_SIZE`, `SAMPLE_RATE_HZ`, `MODEL_PATH`, `LSTM_WINDOW_SIZE`, `LSTM_STRIDE`, `LOG_LEVEL` (Compose also reads `MODEL_DIR` and `MODEL_FILE`) |
| `SIM_` | `src/digitaltwin/simulator/generator.py` | simulator device, boot, seed, windows, sample rate, start time |
| `PHYPHOX_` | `src/digitaltwin/producers/phyphox.py` | phone URL, poll interval, HTTP timeout, producer MQTT account |
| `FALL_DETECTION_` | `src/fall_detection/config.py` | prototype package settings; YAML defaults live in `configs/` |

Inside Compose, the services get their broker and database hosts (`mosquitto`, `postgres`) from `docker-compose.yaml`. The `localhost` values in `.env` apply to processes started on the host.

## MQTT topics and broker permissions

| Topic | Payload | Published by | Read by |
|---|---|---|---|
| `fall/v1/devices/{device_id}/telemetry` | `TelemetrySample` (`src/digitaltwin/schemas/telemetry.py`) | simulator, Phyphox producer | worker |
| `fall/v1/devices/{device_id}/inference` | `InferenceResult` (`src/digitaltwin/schemas/inference.py`) | worker (from the outbox) | `demo-esp32-01` for its own topic (the Phyphox account is write-only) |

Anonymous access is disabled on port 1883. Per-account permissions in [docker/mosquitto/acl.conf](docker/mosquitto/acl.conf):

- `worker` reads all telemetry and writes all inference.
- `demo-esp32-01` writes its own telemetry and reads its own inference.
- `phyphox-iphone-01` may only write its own telemetry.

Port 1884 is a loopback-only listener inside the container, used by the health check. To add a device, add an ACL block, add its account to `scripts/gen-mosquitto-auth.sh`, and regenerate the password file.

## Data model

Created by `alembic/versions/0001_initial.py`:

| Table | Content | Key |
|---|---|---|
| `telemetry_sample` | one row per accepted sample: `event_time`, `received_at`, `accel_x/y/z` (m/s²), `gyro_x/y/z` (rad/s), `schema_version` | `(device_id, boot_id, seq)` |
| `prediction` | one row per scored window: sequence and UTC bounds, `label`, `score`, `model_version`, `mode`, `created_at` | `prediction_id` |
| `outbox_message` | pending MQTT publication of a prediction: `topic`, `payload`, `state` (`pending`/`delivered`/`failed`), attempts, last error | `id` |

`alembic/versions/0002_fall_detection_schema.py` adds the prototype's `fall_session`, `fall_telemetry_sample`, `fall_activity_transition`, `fall_suspected_fall_event` and `fall_simulation_ground_truth` tables. The current runtime does not write to them. Grafana's `grafana_reader` role can `SELECT` only `telemetry_sample` and `prediction`.

## Tests and checks

The repository-backed tests need a PostgreSQL database named `digitaltwin_test`. Create it once in the Compose database:

```bash
docker compose up -d postgres
docker compose exec postgres sh -c 'createdb -U "$POSTGRES_USER" digitaltwin_test'   # errors harmlessly if it exists
```

Then:

```bash
uv sync
uv run pytest                 # unit + database tests
uv run ruff check .
```

Override the test database with `TEST_DATABASE_URL` (runtime tables) and `FALL_DETECTION_TEST_DATABASE_URL` (prototype tables). Both default to `postgresql+asyncpg://digitaltwin:digitaltwin@localhost:5432/digitaltwin_test`. Each test drops and recreates the tables, so never point them at a database you care about.

Other checks used in this project:

```bash
docker compose --profile phyphox --profile simulator config --quiet
bash -n scripts/gen-mosquitto-auth.sh
```

## Further documentation

- [spec/](spec/README.md): product scope and phase specifications, including the end-to-end acceptance matrix ([spec/06](spec/06-end-to-end-verification.md))
- [docs/phyphox.md](docs/phyphox.md): iPhone/Phyphox guide
- [CONTEXT.md](CONTEXT.md): domain vocabulary (device, boot, inference window, prediction, outbox…)
- [docs/adr/](docs/adr/): architecture decisions, starting with how live LSTM inference relates to training and the offline script
- [data_flow.md](data_flow.md) and [state_machines.md](state_machines.md): data movement and lifecycle states
- `docs/research/`, `docs/superpowers/`: research notes, design specs and implementation plans

## Limitations

- **The LSTM sees data unlike its training data.** It was trained on SisFall at 200 Hz with a scaler that was not saved; live telemetry arrives at 26–50 Hz and each window is standardized on its own. Live predictions resemble the offline script's results but do not match them window for window. Predictions are never confirmed falls. See [docs/adr/0001](docs/adr/0001-live-lstm-inference-parity.md).
- **Development security only.** MQTT is plaintext on the LAN (no TLS), and Phyphox Remote Access is unauthenticated HTTP. Use a trusted private network and development passwords, and no real-person data without consent.
- **No retention policy.** All samples and predictions are kept.
- **iPhone path not yet verified on a device.** See [docs/phyphox.md](docs/phyphox.md#verify-on-a-real-iphone).

## License

[MIT](LICENSE)
