# 3. Real mode: the LSTM detector

Real mode runs the trained Keras LSTM `base-w-600` (input 600 × `[AccX, AccY, AccZ, GyroX, GyroY, GyroZ]`, softmax `[Fall, Normal]`) instead of the demo detector. Each 600-sample window, a new one every 100 samples, is rotated −π about z and standardized on its own before scoring; `score` is P(fall) and `label` is the argmax. Why this differs from the training setup (200 Hz, a saved scaler) is recorded in [ADR 0001](../adr/0001-live-lstm-inference-parity.md).

Start the stack first ([setup](01-setup-and-containers.md)).

## 1. Get the model

The model is not stored in this repository. Clone `fall-anomaly-detection` next to it, so this file exists:

```
../fall-anomaly-detection/models/base-w-600/lstm-epoch_19_valloss_0.2680_valacc_0.8901.h5
```

The worker mounts that folder read-only at `/models` and never writes to the file. To use another location, set `DIGITALTWIN_MODEL_DIR` (host folder) and `DIGITALTWIN_MODEL_FILE` (file name in it) in `.env`.

## 2. Switch the worker to real mode

Set the mode in `.env`, so every later `docker compose up` keeps it:

```bash
DIGITALTWIN_MODEL_MODE=real
```

Then rebuild and restart the worker:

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

## 3. Send telemetry

Replay a recorded CSV (`timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ`, epoch seconds, m/s², rad/s) as live telemetry from `demo-esp32-01`. It uses the recording's own timing, a fresh boot ID, and timestamps starting now:

```bash
set -a; . ./.env; set +a   # broker address and the device's MQTT password
uv run digitaltwin-replay ../fall-anomaly-detection/sensor_output/sensor_data_fall_6.csv
```

It prints `replaying 3308 samples as demo-esp32-01 ... over 125.8s` and then `done`. Options: `--speed 4` plays four times faster (timestamps keep the original spacing, so part of the run is briefly in the future); `--device-id` and `--password-env` publish as another device; `--help` lists them all.

Live data from the phone ([Phyphox guide](04-phyphox-live.md)) or the [simulator](02-demo-mode.md) is scored the same way. `uv run digitaltwin-export <file.csv>` writes a stored boot back out in the same CSV format.

The first prediction arrives when a boot has 600 samples (24 s at 25 Hz, 12 s at 50 Hz); after that, one every 100 samples. A sequence gap or a new boot starts the count again.

## 4. See the results

**Avatar:** <http://127.0.0.1:8090> walks or runs with the device and falls on a fall prediction until you press **Acknowledge**.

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

## Back to demo mode, or running on the host

Set `DIGITALTWIN_MODEL_MODE=demo` in `.env` and run `docker compose up -d worker`. Predictions from both detectors stay in the database, told apart by `model_version`.

To run the worker on the host in real mode instead of in Docker:

```bash
uv sync --extra lstm
DIGITALTWIN_MODEL_MODE=real \
DIGITALTWIN_MODEL_PATH=../fall-anomaly-detection/models/base-w-600/lstm-epoch_19_valloss_0.2680_valacc_0.8901.h5 \
uv run digitaltwin-worker
```
