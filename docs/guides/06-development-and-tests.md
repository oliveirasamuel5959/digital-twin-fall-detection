# 6. Development and tests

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

All settings come from environment variables, optionally loaded from `.env`. [.env.example](../../.env.example) documents every variable.

| Prefix | Read by | Covers |
|---|---|---|
| *(none)* | Compose, `scripts/gen-mosquitto-auth.sh` | ports, broker accounts, Postgres bootstrap, Grafana passwords, bridge bind address and port |
| `DIGITALTWIN_` | `src/digitaltwin/config.py` | worker MQTT and database connection, `MODEL_MODE` (`demo`/`real`), `WINDOW_SIZE`, `SAMPLE_RATE_HZ`, `MODEL_PATH`, `LSTM_WINDOW_SIZE`, `LSTM_STRIDE`, `LOG_LEVEL` (Compose also reads `MODEL_DIR` and `MODEL_FILE`) |
| `SIM_` | `src/digitaltwin/simulator/generator.py` | simulator device, boot, seed, windows, sample rate, start time |
| `PHYPHOX_` | `src/digitaltwin/producers/phyphox.py` | phone URL, poll interval, HTTP timeout, producer MQTT account |
| `FALL_DETECTION_` | `src/fall_detection/config.py` | prototype package settings; YAML defaults live in `configs/` |

Inside Compose, the services get their broker and database hosts (`mosquitto`, `postgres`) from `docker-compose.yaml`. The `localhost` values in `.env` apply to processes started on the host.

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

## Architecture diagram

The README's diagram is [docs/architecture/architecture.drawio](../architecture/architecture.drawio). Edit it in draw.io (desktop or <https://app.diagrams.net>), then regenerate the animated SVG:

```bash
scripts/export-architecture.sh
```

It runs the headless draw.io image in Docker, keeps the diagram embedded in the SVG (so the SVG also opens in draw.io) and strips draw.io's bitmap label fallbacks, which would make the file about twelve times larger.
