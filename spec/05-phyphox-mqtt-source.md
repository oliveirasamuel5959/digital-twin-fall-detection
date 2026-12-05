# Phyphox iOS HTTP Source

Purpose: specify live iPhone motion capture with Phyphox Remote Access and a Python producer that polls it over HTTP and publishes the existing canonical telemetry contract. The ESP32 DevKit + MPU6050 implementation is deferred, not part of this phase.

## Data path

```mermaid
flowchart LR
  phone[iPhone: Phyphox Remote Access] -->|HTTP GET /get, new readings since last poll| producer[Python Phyphox producer]
  producer -->|25 Hz canonical samples, QoS 1| telemetry[fall/v1/devices/{device_id}/telemetry]
  telemetry --> worker[Existing worker, unchanged]
```

The producer (`digitaltwin-phyphox`, `src/digitaltwin/producers/phyphox.py`) is the only new runtime component. It stores nothing itself. The existing worker continues to subscribe to the canonical telemetry topic and validates each message with the existing `TelemetrySample` contract. The producer is opt-in: it runs only under the Compose `phyphox` profile or when started by hand.

## Source contract

- Phyphox Remote Access must be enabled on a running experiment that records acceleration including gravity and the gyroscope, with buffers `accX`, `accY`, `accZ` and `gyroX`, `gyroY`, `gyroZ` plus one time buffer per sensor (`acc_time`, `gyro_time` by default; `PHYPHOX_ACC_TIME_BUFFER`, `PHYPHOX_GYRO_TIME_BUFFER`). The project's `digitaltwin` experiment provides exactly these, samples both sensors at 50 Hz and keeps unlimited buffers.
- **Start from now.** The first request is `GET {base_url}/get?acc_time&gyro_time`, which returns only the newest timestamp of each sensor and the experiment `session`. History recorded before the producer started is not published.
- **Incremental reads.** Every later request asks for all readings after the newest time already received, per sensor: `accX=<t>|acc_time&accY=<t>|acc_time&accZ=<t>|acc_time&acc_time=<t>` and the same for the gyroscope (`|` sent as `%7C`; `full` while a sensor has never reported). Phyphox returns the values whose time is greater than `<t>`, so nothing is read twice, and a failed or slow request loses nothing: the next one asks again from the same point.
- The response must be a JSON object with a `status` object and, for each sensor, its time buffer and three axis buffers of equal length. Otherwise the whole poll is rejected and nothing advances. Readings whose time or any axis is not a finite number (Phyphox sends NaN and infinity as `null`) are dropped and counted; nothing is zero-filled.
- **Pause.** A response with `status.measuring` not `true` is a pause. Readings it carries are still used; the run then breaks, and the next data after the pause starts a new run with a new time anchor (Phyphox experiment time skips pauses).
- **Session change.** A different `status.session` means the experiment was switched or restarted: the producer starts from now again and breaks the run.
- HTTP errors, timeouts, connection failures and invalid JSON fail the poll. Requests are sent one at a time, every `PHYPHOX_POLL_INTERVAL_S` (default 0.1 s), with a `PHYPHOX_HTTP_TIMEOUT_S` timeout (default 2 s). A body over 8 MiB (a backlog of roughly 15 minutes) is dropped and the producer starts from now.
- The base URL must be `http` or `https` with a host and must not contain credentials, a query or a fragment.

## Fixed-rate output

The two sensors sample on their own clocks. The producer aligns them on one grid of `PHYPHOX_OUTPUT_RATE_HZ` (default **25 Hz**, every 40 ms of sensor time), starting where both sensors have data, and linearly interpolates each axis between the two nearest readings of its sensor. This is point sampling like the ~26 Hz recordings the LSTM detector was validated on (ADR 0001); there is no anti-alias filter. A grid point is published once both sensors have readings at or after it.

## Canonical mapping

For each grid point the producer emits one `TelemetrySample`:

- `device_id`: configured stable identity (default `phyphox-iphone-01`) meeting the existing device-ID rules. Never a person's name, Apple ID, phone name or IP address.
- `boot_id`: one random UUID per producer process. A restart starts a new boot.
- `seq`: starts at 0 and advances by one after each broker-acknowledged publish. After a **break** (see Outages) the next sample skips one sequence number.
- `ts_utc`: the grid point's **sensor time mapped to UTC**. When the first readings of a run arrive, the newest one is anchored to the host's receive time; every other sample is placed by its distance in sensor time from that anchor. Spacing is therefore exact (40 ms); the absolute time carries the anchor's network latency (tens of ms).
- `accel` / `gyro`: interpolated values, otherwise unchanged. Gravity is not subtracted and axes are not rotated. Units are m/s² and rad/s.

## Outages

A **break** skips one sequence number, so the worker's gap rule ends the gap-free run and no inference window joins motion from both sides. Breaks happen when:

- either sensor's readings are more than 3 s apart in sensor time (the sensor stalled or the phone lost data); nothing is interpolated across such a gap;
- the measurement is paused, or the experiment session changes.

Network stalls are **not** breaks: the backlog is read on the next successful poll and published in order. The producer logs the first failure of a stall with its reason (for example `Connection refused`, `timed out`), the recovery with its duration, and every 10 s the published sample rate and failed polls.

## Publishing, retry and security

- Publish to `fall/v1/devices/{device_id}/telemetry` at QoS 1, not retained. The producer never subscribes.
- On an MQTT or socket error the connection is discarded and the **identical** sample (same `boot_id`, `seq`, `ts_utc` and payload) is retried after a fixed delay before any new poll, so QoS 1 redelivery remains idempotent through the existing `(device_id, boot_id, seq)` key.
- The producer's broker identity equals its device ID and may **only write** its own canonical telemetry topic: no reads, no inference publishing. Worker and demo-device ACLs are unchanged.
- Invalid configuration fails before any HTTP or MQTT connection, reporting field names without echoing rejected values.
- Phyphox Remote Access is unauthenticated HTTP and the broker's LAN listener is plaintext MQTT: trusted-LAN development only, non-sensitive test motion only. Real-person capture requires consent and the project's data-retention/privacy policy.

## Acceptance criteria

### Automated/software checks

- URL tests show the start-from-now request and per-sensor incremental thresholds with full float precision.
- Parser tests accept the two-sensor response, drop non-finite readings while still advancing time, and reject malformed responses.
- Resampler tests show a fixed 25 Hz grid from 50/100 Hz sensors sampled at different instants, linear interpolation, identical output however batches are split, a break on a sensor gap over 3 s and no interpolation across it.
- Stream tests (fake phone) show: history before start is skipped; a failed poll loses nothing; pauses and session changes break the run and re-anchor time; an oversized backlog restarts from now.
- Producer tests show sequence advancing only on acknowledged publish, identical-sample retry, one skipped sequence number per break, a new boot ID per run, QoS 1 non-retained publishing and no subscription.
- ACL tests show the producer can only write its own telemetry topic; worker and demo permissions are unchanged.
- Export tests show a stored boot written in the collector CSV format reads back through `digitaltwin-replay` with the same values and spacing.
- The worker, canonical schema, ingest path, windowing and simulator remain unchanged.

### iPhone bench checks (pending until verified on a device)

- Record iOS and Phyphox versions and the experiment used; confirm its buffer names match the six requested.
- Confirm the computer can reach the phone's Remote Access address, including from the Compose container.
- Confirm the published rate is 25 Hz with no breaks over a representative run, and record failed polls.
- At rest, confirm acceleration magnitude is about 9.81 m/s² and identify the axis carrying gravity for the chosen orientation; confirm gyroscope rad/s semantics.
- Confirm rows persist with one `boot_id` and increasing `seq`, and the dashboard shows the device.
- Test foreground/screen-lock behaviour and a producer restart (new boot, no window across it).
- Do not mark the live-source bench acceptance complete until these checks pass. ESP32/MPU6050 support remains deferred to a future phase.

## Live LSTM inference

The worker runs in real mode (`DIGITALTWIN_MODEL_MODE=real`) on Phyphox telemetry exactly as it does on replayed CSVs ([ADR 0001](../docs/adr/0001-live-lstm-inference-parity.md)): 600-sample windows, a new one every 100 samples, each standardized on its own. Nothing in the worker changes for this.

- **Wear position:** the phone is worn at the waist, as in the recordings the LSTM detector was validated on.
- **Real-time means:** the first prediction about 600 samples after the producer starts (roughly 12–23 s), then one every 100 samples (roughly 2–4 s). Results go to Grafana and the existing inference topic; there is no push alerting.
- **Export.** `digitaltwin-export` writes one stored boot in the collector CSV format (`timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ`, epoch seconds, acceleration as stored with gravity), so the same samples can be scored by the offline script and by `digitaltwin-replay`.

### Bench protocol

The producer runs on the host first; the Compose `phyphox` profile is checked only afterwards. Phone at the waist, Phyphox in the foreground, screen on.

1. **At rest, 60 s.** Achieved rate, failures and overruns; |a| ≈ 9.81 m/s²; which axis carries gravity.
2. **Normal activity, 2 min** (walk, sit, stand).
3. **Five falls onto a mattress**, at least 30 s apart, each followed by about 5 s lying still. The operator writes down each fall's wall-clock start time (to about 1 s) in the bench notes under `docs/bench/`. These times score the run only; they are never stored as ground-truth labels.
4. **Producer restart and screen lock.** A restart starts a new boot and no window spans it; record what a screen lock does.

### Done when

- Each of the five falls is followed by an LSTM fall prediction no later than one stride after the window that first contains the whole fall.
- The normal-activity session has no more fall predictions per minute than `digitaltwin-replay` of `sensor_data_normal.csv`.
- Every iPhone bench check above passes, and the bench notes report the achieved rate, the time one window covers, time to first prediction and the prediction interval, next to the same figures for the CSVs.
- Each bench boot is exported and scored by the offline script; the bench notes compare its fall regions with the live ones.
