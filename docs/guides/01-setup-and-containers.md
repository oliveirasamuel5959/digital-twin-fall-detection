# 1. Setup and containers

Everything runs in Docker Compose. This guide gets the stack up; then drive it with the [simulator](02-demo-mode.md), a [recorded CSV under the LSTM](03-real-mode-lstm.md) or a [live iPhone](04-phyphox-live.md).

## Prerequisites

- Docker with Docker Compose v2
- Python 3.13 and [`uv`](https://docs.astral.sh/uv/), for tests and for running components on the host
- For live data: an iPhone with Phyphox, on the same trusted private network as this computer

## 1. Create the local environment file

```bash
cp .env.example .env
```

Edit `.env` in your editor and replace every `replace-with-…` placeholder, at least `GRAFANA_ADMIN_PASSWORD` and `GRAFANA_DB_PASSWORD`, plus `PHYPHOX_MQTT_PASSWORD` if you will use the iPhone. `.env` is git-ignored; never commit it. The development defaults for the worker, bridge and demo-device MQTT passwords work as they are, but they are not secrets. [.env.example](../../.env.example) documents every variable; see also [Configuration](06-development-and-tests.md#configuration).

## 2. Generate the broker password file

```bash
scripts/gen-mosquitto-auth.sh
```

This runs `mosquitto_passwd` in the `eclipse-mosquitto:2` image and writes `docker/mosquitto/passwd` (git-ignored) with six accounts: `worker`, `demo-esp32-01`, `phyphox-iphone-01`, `bridge`, and `context` and `iotagent` for the FIWARE profile ([guide 7](07-fiware-context.md)). It **overwrites** the file each time. Run it again whenever you change MQTT credentials in `.env`, then `docker compose restart mosquitto`.

## 3. Start the stack

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f worker      # expect "subscribed to fall/v1/devices/+/telemetry"
```

`migrate` and `grafana-db-setup` run once and exit; the other services stay up.

| Service | Role | Starts with |
|---|---|---|
| `mosquitto` | MQTT broker; password and ACL authentication on port 1883 | `up` |
| `postgres` | PostgreSQL 16 | `up` |
| `migrate` | One-shot `alembic upgrade head` | `up` |
| `grafana-db-setup` | One-shot: creates the read-only `grafana_reader` role, and the `cygnus` role with its `falldetection` schema | `up` |
| `worker` | `digitaltwin-worker` | `up` |
| `grafana` | Grafana 11.6 bound to `127.0.0.1:3000`, datasource and dashboard provisioned | `up` |
| `bridge` | `digitaltwin-bridge`: the avatar UI and its API on `127.0.0.1:8090` | `up` |
| `simulator` | `digitaltwin-simulate`: a finite run, then exits | `--profile simulator` |
| `phyphox-producer` | `digitaltwin-phyphox`: polls the phone until stopped | `--profile phyphox` |
| `mongo-db`, `orion`, `iot-agent`, `cygnus`, `fiware-provision`, `context` | FIWARE context layer ([guide 7](07-fiware-context.md)) | `--profile fiware` |

Then open:

- **Avatar:** <http://127.0.0.1:8090>. It shows *No live data* until a device publishes.
- **Grafana:** <http://127.0.0.1:3000>, user `admin`, password `GRAFANA_ADMIN_PASSWORD`, dashboard **Fall Detection Observability**.

## Grafana password reset

Grafana applies `GRAFANA_ADMIN_PASSWORD` only when its data volume is first created. If the password in `.env` changed afterwards, or was changed in the UI, sign-in fails. To set it back to the `.env` value without putting it on the command line:

```bash
set -a; . ./.env; set +a
printf '%s\n' "$GRAFANA_ADMIN_PASSWORD" \
  | docker compose exec -T grafana grafana cli admin reset-admin-password --password-from-stdin
```

## Stop or reset

```bash
docker compose down        # stop, keep data
docker compose down -v     # stop and delete broker, database and Grafana volumes
```
