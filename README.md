# Fall-Detection Digital Twin

A local development stack for motion telemetry, persistence, demo inference and Grafana. Two telemetry sources exist:

- **Simulator** — deterministic, seeded; the source for repeatable end-to-end checks.
- **Phyphox producer** — live iPhone motion data from Phyphox Remote Access (opt-in).

```text
iPhone Phyphox Remote Access  HTTP GET /get?accX&accY&accZ&gyroX&gyroY&gyroZ
    → digitaltwin-phyphox producer (polls, validates, one sample per poll)
    → MQTT fall/v1/devices/phyphox-iphone-01/telemetry (QoS 1, canonical TelemetrySample)
    → worker (unchanged) → PostgreSQL → predictions → Grafana
```

The producer stores nothing itself: it only turns each successful poll into one canonical telemetry message. The worker persists, windows and scores it exactly as it does simulator data.

> **Status:** the producer is implemented and unit-tested. It has **not yet been verified against a real iPhone**: the selected Phyphox channel, units, axis orientation, gravity behaviour and achievable poll rate still need a manual smoke test (see [Verify on a real iPhone](#verify-on-a-real-iphone)).

## Prerequisites

- Docker with Docker Compose
- Python 3.13 and `uv` (for running checks or the producer on the host)
- An iPhone with Phyphox installed
- A **trusted private network** shared by the iPhone and this computer

**Trust boundary.** Phyphox Remote Access is unauthenticated plain HTTP: anyone on the network can read the phone's sensor data and control the experiment. The MQTT broker's LAN listener is plaintext. Use a private Wi-Fi network or a password-protected hotspot you control, non-sensitive test motion only, and development-only passwords.

## 1. Start Phyphox Remote Access

1. Open a Phyphox experiment that records **acceleration including gravity** (not linear acceleration) and the gyroscope, and whose data buffers are named exactly `accX`, `accY`, `accZ`, `gyroX`, `gyroY`, `gyroZ`. Buffer names differ between experiments; step 4 shows how to check them.
2. In the experiment menu, enable **Allow remote access**. Phyphox shows a URL such as `http://192.168.0.11:8080` (on iOS the default port is 80 unless changed in Phyphox settings).
3. Start the measurement (▶). `/get` only returns data while the experiment is running.
4. From this computer, confirm the phone is reachable and list the buffers the experiment returns (names only, no values):

   ```bash
   curl -s 'http://<phone-address>/get?accX&accY&accZ&gyroX&gyroY&gyroZ' \
     | python3 -c 'import json,sys; print(sorted(json.load(sys.stdin)["buffer"]))'
   ```

   All six names must appear.

Keep Phyphox in the foreground with the screen on; background operation is untested.

## 2. Configure local settings

If you have no `.env` yet, copy the template; otherwise add the `PHYPHOX_*` block from `.env.example` to your existing `.env` by hand:

```bash
cp .env.example .env   # only if .env does not exist yet
```

Then edit `.env` in your editor (not via shell commands, which end up in history):

| Variable | Meaning |
|---|---|
| `PHYPHOX_BASE_URL` | The exact address Phyphox displays under Remote Access, e.g. `http://192.168.0.11:8080`. No query string, credentials or fragment; a trailing slash is fine. The producer appends `/get?accX&accY&accZ&gyroX&gyroY&gyroZ` itself. |
| `PHYPHOX_DEVICE_ID` | Device identity in telemetry; default `phyphox-iphone-01`. |
| `PHYPHOX_POLL_INTERVAL_S` | Poll **target**, default `0.02` (20 ms ≈ 50 Hz). |
| `PHYPHOX_HTTP_TIMEOUT_S` | Per-request timeout, default `1.0`. |
| `PHYPHOX_MQTT_USERNAME` | Broker login; must equal the device ID so the ACL matches. |
| `PHYPHOX_MQTT_PASSWORD` | A unique local development password (required; empty fails at startup). |

The broker ACL lets `phyphox-iphone-01` **only publish** to `fall/v1/devices/phyphox-iphone-01/telemetry`; it cannot read any topic or publish inference. If you change the device ID, add a matching block to `docker/mosquitto/acl.conf`.

## 3. Generate broker credentials and start the stack

The Mosquitto password file is built from `.env`. Regenerating it **overwrites** `docker/mosquitto/passwd` with the worker, demo-device and Phyphox producer accounts:

```bash
scripts/gen-mosquitto-auth.sh
docker compose up -d                       # broker, database, worker, Grafana
docker compose restart mosquitto           # only if it was already running
```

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

Startup logs the device, boot ID and poll target. Every 10 s it logs the **achieved** success rate with counts of failed polls and scheduler overruns. A configuration error exits immediately with code 2, naming the field (rejected values are never echoed).

## What the data means

- **Strict validation.** Each poll requires all six buffers present, non-empty, numeric and finite; the latest value of each is used. Any missing, empty, `null`, string, boolean, NaN or infinite value — or any HTTP error, timeout or invalid JSON — rejects the whole poll. Nothing is replaced with zero, and a rejected poll publishes nothing and consumes no sequence number.
- **Acceleration is forwarded unchanged,** including gravity. Nothing is subtracted from any axis. Units are whatever the Phyphox channel provides — documented as m/s² for acceleration and rad/s for gyroscope.
- **Timestamps are approximate.** `ts_utc` is this computer's UTC time when the HTTP response arrived. It includes network and scheduling latency; it is **not** the sensor's event time.
- **20 ms is a target, not a guarantee.** The loop polls on a fixed 20 ms grid; when a poll or publish runs late, missed slots are skipped (counted as overruns), never replayed in a burst. Polling is not lossless: samples the phone took between polls are not seen. No 50 Hz, gap-free or sensor-rate claim is made — read the achieved rate in the logs.
- **Repeats are kept.** If the phone returns the same values twice, both polls are published as separate samples with distinct sequence numbers.
- **Identity.** Each producer process gets a new `boot_id`; `seq` starts at 0 and advances only after the broker acknowledges the publish. A failed publish is retried with the identical sample, so QoS 1 redelivery stays idempotent in the database.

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

Grafana runs at <http://127.0.0.1:3000>. Open **Fall Detection Observability**, choose `phyphox-iphone-01` in the **device** selector, and narrow the time range to the last 5–15 minutes. Predictions are demo-model outputs, not confirmed falls.

## Simulator

The deterministic simulator remains available and unaffected:

```bash
docker compose --profile simulator run --rm simulator digitaltwin-simulate
```

## Troubleshooting

- **Every poll fails (`URLError`, `TimeoutError`):** Remote Access is off, the experiment is stopped, the address/port differs from `PHYPHOX_BASE_URL`, or the phone and computer are on different networks. Try the `curl` check in step 1. Inside Compose the container reaches the phone through the host's network; a host firewall or VPN can block it.
- **Responses rejected ("missing buffer …"):** the running experiment does not expose all six buffer names. Pick an experiment providing both accelerometer and gyroscope with exactly those names.
- **Config error at startup:** the log names the field — usually an empty `PHYPHOX_BASE_URL` or `PHYPHOX_MQTT_PASSWORD`, or a URL containing a query string or credentials.
- **Publish keeps retrying:** the broker is down or rejects the login. Check `docker compose logs mosquitto`; make sure you regenerated `docker/mosquitto/passwd` after setting the password, and restarted Mosquitto.
- **ACL denial in broker logs:** the username must equal the device ID, and `acl.conf` must have a block for that device.
- **Low achieved rate / many overruns:** Wi-Fi latency or a slow phone. Raise `PHYPHOX_POLL_INTERVAL_S` or move closer to the access point; the rate is what it is — the producer does not fill gaps.
- **No data in Grafana:** select the right device and a recent time range; confirm rows exist with the query above.

## Verify on a real iPhone

Not yet done. To complete it: run the producer against the phone for a minute, record the achieved rate from the logs, confirm rows arrive with one `boot_id` and increasing `seq`, confirm the at-rest magnitude is about 9.81, and note which physical axis carries gravity for your phone orientation.
