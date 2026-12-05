# Phyphox iPhone Source

Purpose: stream live iPhone motion data into the pipeline by polling Phyphox Remote Access with the `digitaltwin-phyphox` producer. For the overall stack see the [README](../README.md) and the [guides](guides/README.md); the short path with the wear position is [guide 4](guides/04-phyphox-live.md); the specification is [spec/05](../spec/05-phyphox-mqtt-source.md).

```mermaid
flowchart LR
  phone["iPhone: Phyphox Remote Access"] -->|"HTTP GET /get, every ~20 ms"| producer["digitaltwin-phyphox"]
  producer -->|"TelemetrySample, MQTT QoS 1"| broker["Mosquitto<br/>fall/v1/devices/phyphox-iphone-01/telemetry"]
  broker --> worker["worker"] --> db[("PostgreSQL")] --> grafana["Grafana"]
```

The producer stores nothing itself: it turns each successful poll into one canonical telemetry message, which the worker persists, windows and scores exactly like simulator data.

> **Status:** implemented and unit-tested, **not yet verified against a real iPhone**. Channel, units, axis orientation, gravity behaviour and achievable poll rate still need the manual check at the end of this page.

**Trust boundary.** Phyphox Remote Access is unauthenticated plain HTTP: anyone on the network can read the phone's sensor data and control the experiment. The MQTT broker's LAN listener is plaintext. Use a private Wi-Fi network or a password-protected hotspot you control, non-sensitive test motion only, and development-only passwords.

## 1. Start Phyphox Remote Access

1. Open a Phyphox experiment that records **acceleration including gravity** (not linear acceleration) and the gyroscope, with buffers named `accX`, `accY`, `accZ`, `gyroX`, `gyroY`, `gyroZ` and a time buffer per sensor (`acc_time`, `gyro_time`). The project's `digitaltwin` experiment has exactly these and samples both sensors at 50 Hz. Buffer names differ between experiments; step 4 shows how to check them.
2. In the experiment menu, enable **Allow remote access**. Phyphox shows a URL such as `http://192.168.0.11:8080` (on iOS the default port is 80 unless changed in Phyphox settings).
3. Start the measurement (▶). A pause (`status.measuring` false) ends the current run; the data after it starts a new one.
4. From this computer, confirm the phone is reachable and list the buffers the experiment returns (names only, no values):

   ```bash
   curl -s 'http://<phone-address>/config' \
     | python3 -c 'import json,sys; print(sorted(b["name"] for b in json.load(sys.stdin)["buffers"]))'
   ```

   All six axis names and both time buffers must appear. Different time-buffer names go in `PHYPHOX_ACC_TIME_BUFFER` / `PHYPHOX_GYRO_TIME_BUFFER`.

Locking the screen stops data, because Phyphox pauses the measurement; after unlocking, press ▶ again. Observed on a real iPhone on 2026-12-05.

## 2. Configure local settings

If you have no `.env` yet, copy the template; otherwise add the `PHYPHOX_*` block from `.env.example` to your existing `.env` by hand:

```bash
cp .env.example .env   # only if .env does not exist yet
```

Then edit `.env` in your editor (not via shell commands, which end up in history):

| Variable | Meaning |
|---|---|
| `PHYPHOX_BASE_URL` | The exact address Phyphox displays under Remote Access, e.g. `http://192.168.0.11:8080`. No query string, credentials or fragment; a trailing slash is fine. The producer builds the `/get` queries itself. |
| `PHYPHOX_DEVICE_ID` | Device identity in telemetry; default `phyphox-iphone-01`. |
| `PHYPHOX_POLL_INTERVAL_S` | Time between requests, default `0.1`. Each request fetches every reading since the last one, so this sets latency, not the data rate. Don't go much lower: Phyphox serves one request at a time. |
| `PHYPHOX_HTTP_TIMEOUT_S` | Per-request timeout, default `2.0`. |
| `PHYPHOX_OUTPUT_RATE_HZ` | Published rate, default `25` (the readings are aligned to this grid). |
| `PHYPHOX_ACC_TIME_BUFFER`, `PHYPHOX_GYRO_TIME_BUFFER` | The experiment's time buffers, default `acc_time` / `gyro_time`. |
| `PHYPHOX_MQTT_USERNAME` | Broker login; must equal the device ID so the ACL matches. |
| `PHYPHOX_MQTT_PASSWORD` | A unique local development password (required; empty fails at startup). |

The broker ACL lets `phyphox-iphone-01` **only publish** to `fall/v1/devices/phyphox-iphone-01/telemetry`; it cannot read any topic or publish inference. If you change the device ID, add a matching block to `docker/mosquitto/acl.conf`.

## 3. Generate broker credentials and start the stack

Regenerate the broker password file so it includes the producer account, then start (or restart) the stack, as described in [Setup and containers](guides/01-setup-and-containers.md) steps 2–3. `scripts/gen-mosquitto-auth.sh` **overwrites** `docker/mosquitto/passwd`; restart Mosquitto afterwards if it was already running.

## 4. Run the producer

In Compose (opt-in profile; the default `docker compose up` does not start it):

```bash
docker compose --profile phyphox up -d phyphox-producer
docker compose logs -f phyphox-producer
```

Or on the host (connects to the broker at `localhost:1883` by default):

```bash
uv run digitaltwin-phyphox
```

Startup logs the device, boot ID, poll interval and output rate. Every 10 s it logs the published samples per second (25 on average; it swings while a backlog is caught up) and failed polls. A network stall is logged once with its reason (`Connection refused`, `timed out`, …) and again when the phone answers, with its duration. A configuration error exits immediately with code 2, naming the field (rejected values are never echoed).

## What the data means

- **Nothing is lost to the network.** Each request asks for every reading after the newest one already received, per sensor. A failed or slow request is simply repeated from the same point, and the backlog is published in order when the phone answers again. A backlog over 8 MiB (about 15 minutes) is dropped and the producer starts from now.
- **Fixed 25 Hz.** Accelerometer and gyroscope readings are aligned on one 40 ms grid of sensor time by linear interpolation, so every published sample has all six axes and the spacing is exact, whatever the Wi-Fi does.
- **Timestamps are sensor time.** `ts_utc` is the phone's experiment time, anchored to this computer's clock when a run's first readings arrive. Spacing is exact; absolute time is off by the anchor's network latency (tens of ms).
- **Validation.** A response missing a buffer, with unequal buffer lengths or invalid JSON fails the poll; nothing advances and it is retried. Readings whose time or any axis is not finite (`null` from Phyphox) are dropped and counted; nothing is replaced with zero.
- **Acceleration is forwarded unchanged,** including gravity. Nothing is subtracted from any axis. Units are m/s² for acceleration and rad/s for gyroscope.
- **Identity and breaks.** Each producer process gets a new `boot_id`; `seq` starts at 0 and advances only after the broker acknowledges the publish. A failed publish is retried with the identical sample, so QoS 1 redelivery stays idempotent in the database. A **break** skips one `seq`, so no inference window joins motion from both sides: when a sensor's readings are more than 3 s apart, when the measurement is paused, or when the experiment session changes. Network stalls are not breaks.

## Inspect the results

Recent stored samples:

```bash
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
  SELECT boot_id, count(*), min(event_time), max(event_time)
  FROM telemetry_sample WHERE device_id = '\''phyphox-iphone-01'\''
  GROUP BY boot_id ORDER BY max(event_time) DESC LIMIT 5;"'
```

At-rest sanity check — with the phone lying still, acceleration magnitude should be about 9.81 if the channel includes gravity in m/s²:

```bash
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
  SELECT avg(sqrt(accel_x^2 + accel_y^2 + accel_z^2)) AS g_estimate
  FROM (SELECT * FROM telemetry_sample WHERE device_id = '\''phyphox-iphone-01'\''
        ORDER BY event_time DESC LIMIT 200) recent;"'
```

Grafana runs at <http://127.0.0.1:3000>. Open **Fall Detection Observability**, choose `phyphox-iphone-01` in the **device** selector, and narrow the time range to the last 5–15 minutes. Predictions come from whichever detector the worker runs — the demo detector by default, the LSTM in [real mode](guides/03-real-mode-lstm.md). Either way they are model outputs, not confirmed falls.

## Live LSTM inference

Switch the worker to [real mode](guides/03-real-mode-lstm.md), wait for `subscribed to ...` in its logs, then start the producer. Wear the phone **at the waist, upside down, screen facing out**, as in the recordings the model was validated on ([figure](media/phone-axes-waist.svg)).

- At 25 Hz the first prediction appears 24 s after the producer starts, then one every 4 s. A fall shows up in the first window that ends after it, so up to about 4 s later, and stays visible in windows for 24 s.
- After a break (pause, session change, sensor gap over 3 s) the worker starts fresh windows; the first prediction then again needs 24 s.

Export a run to compare it with the offline script or replay it later (exports stay in the git-ignored `data/bench/`):

```bash
uv run digitaltwin-export data/bench/<name>.csv                 # most recent boot of phyphox-iphone-01
uv run digitaltwin-export --boot-id <uuid> data/bench/<name>.csv
```

## Troubleshooting

- **Every poll fails (`Connection refused`, `timed out`, `No route to host`):** Remote Access is off, the experiment is stopped, the address/port differs from `PHYPHOX_BASE_URL`, or the phone and computer are on different networks. Try the `curl` check in step 1. Inside Compose the container reaches the phone through the host's network; a host firewall or VPN can block it.
- **Polls fail with "missing buffer …":** the running experiment lacks one of the axis or time buffers. Check `/config` (step 1) and set the time-buffer names if they differ.
- **Config error at startup:** the log names the field — usually an empty `PHYPHOX_BASE_URL` or `PHYPHOX_MQTT_PASSWORD`, or a URL containing a query string or credentials.
- **Publish keeps retrying:** the broker is down or rejects the login. Check `docker compose logs mosquitto`; make sure you regenerated `docker/mosquitto/passwd` after setting the password, and restarted Mosquitto.
- **ACL denial in broker logs:** the username must equal the device ID, and `acl.conf` must have a block for that device.
- **Frequent timeouts:** usually Wi-Fi, or a second client polling the same phone (Phyphox serves one request at a time; stop any other producer or browser tab on Remote Access). Data is not lost, but the avatar and predictions lag behind. The phone's hotspot is faster than most home Wi-Fi.
- **No data in Grafana:** select the right device and a recent time range; confirm rows exist with the query above.

## Verify on a real iPhone

Partly done on 2026-12-05; see [the bench notes](bench/phyphox-live-lstm-2026-12-05.md). Data path, restart, screen lock, pauses and the gravity axis (Y, about 9.8 m/s² at rest) are verified. Detection quality is **not**: over home Wi-Fi the rate was 12–23 Hz, so windows covered about 43 s and the spec/05 *Done when* criteria were not met. Next: repeat the bench protocol on the phone's personal hotspot with Auto-Lock off.
