# 2. Demo mode: the simulator

Drive the stack with deterministic simulated telemetry, scored by the demo detector. Start the stack first ([setup](01-setup-and-containers.md)).

The worker runs the demo detector by default (`DIGITALTWIN_MODEL_MODE=demo`). It scores a window by its peak angular-velocity magnitude divided by √3, capped at 1, and labels it a fall when the score is at least 0.5 (`src/digitaltwin/detectors.py`). It exists only to exercise the data path.

## 1. Publish simulated telemetry

```bash
docker compose --profile simulator run --rm simulator \
  digitaltwin-simulate --start-utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```

By default the simulator publishes 300 samples at 50 Hz as device `demo-esp32-01`: 3 windows of 100 samples, under a fresh random `boot_id`. Every third window, starting with the first, is generated as fall-like motion. Those ground-truth labels are printed to stderr and never sent over MQTT. `--start-utc` stamps the samples with the current time. Without it they start at the fixed `2026-01-15T12:00:00Z`, which keeps runs reproducible but falls outside Grafana's default "last 6 hours" view.

Other options (`--seed`, `--n-windows`, `--window-size`, `--fall-every-n-windows`, `--boot-id`, `--labels-out`, …) are listed by `digitaltwin-simulate --help`. The Compose service also reads the `SIM_*` values from `.env`.

## 2. Check the results

**Avatar:** open <http://127.0.0.1:8090>. It follows the most recently active device, stands still, walks or runs with it, and falls and stays down on a fall prediction until you press **Acknowledge** ([spec/07](../../spec/07-digital-twin-avatar.md)).

**Grafana:** open <http://127.0.0.1:3000>, sign in as `admin` with your `GRAFANA_ADMIN_PASSWORD`, open **Fall Detection Observability**, pick the device in the **device** selector, and set the time range to cover the run. The panels show the accelerometer (m/s²) and gyroscope (rad/s) with red **Fall detected** regions for windows predicted as falls (overlapping windows stack darker), color-coded cards for the sample count, duration and measured sampling rate of the selected range, prediction scores and a prediction table. The dashboard refreshes every 5 s.

**PostgreSQL:**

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

A default simulator run gives 300 samples and 3 predictions, all with `mode = demo` and `outbox = delivered`.

**MQTT:** to watch the predictions as they are published, see [MQTT and debugging](05-mqtt-and-debugging.md#watch-mqtt-traffic).
