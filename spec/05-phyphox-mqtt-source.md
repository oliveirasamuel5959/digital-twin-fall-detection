# Phyphox iOS HTTP Source

Purpose: specify live iPhone motion capture with Phyphox Remote Access and a Python producer that polls it over HTTP and publishes the existing canonical telemetry contract. The ESP32 DevKit + MPU6050 implementation is deferred, not part of this phase.

## Data path

```mermaid
flowchart LR
  phone[iPhone: Phyphox Remote Access] -->|HTTP GET /get, polled| producer[Python Phyphox producer]
  producer -->|one canonical sample per successful poll, QoS 1| telemetry[fall/v1/devices/{device_id}/telemetry]
  telemetry --> worker[Existing worker, unchanged]
```

The producer (`digitaltwin-phyphox`, `src/digitaltwin/producers/phyphox.py`) is the only new runtime component. It stores nothing itself. The existing worker continues to subscribe to the canonical telemetry topic and validates each message with the existing `TelemetrySample` contract. The producer is opt-in: it runs only under the Compose `phyphox` profile or when started by hand.

## Source contract

- Phyphox Remote Access must be enabled on a running experiment that records acceleration including gravity and the gyroscope. The producer requests `GET {base_url}/get?accX&accY&accZ&gyroX&gyroY&gyroZ`, where `base_url` is the address Phyphox shows under Remote Access.
- The response is a JSON object; for each of the six names the producer reads `response["buffer"][name]["buffer"][-1]`, the latest value.
- All six buffers must be present and non-empty, and each latest value must be a finite JSON number (not boolean, string, `null`, NaN or ±Infinity). Otherwise the whole poll is rejected. There is no zero or default fallback.
- The response's `status.measuring` must be `true`; a missing status, or any other value, rejects the poll. When the measurement is paused (for example after a screen lock), Phyphox keeps answering `/get` with the last recorded values, and publishing them would feed frozen data to the detector. A pause longer than 3 s is therefore an outage (see Rate and timing).
- HTTP errors, timeouts, connection failures, bodies over 1 MiB and invalid JSON also reject the poll.
- The base URL must be `http` or `https` with a host and must not contain credentials, a query or a fragment.

## Canonical mapping

For each successful poll the producer emits one `TelemetrySample`:

- `device_id`: configured stable identity (default `phyphox-iphone-01`) meeting the existing device-ID rules. Never a person's name, Apple ID, phone name or IP address.
- `boot_id`: one random UUID per producer process. A restart starts a new boot.
- `seq`: starts at 0 and advances by one after each broker-acknowledged publish. A rejected poll consumes no sequence number, with one exception: after an **outage** (see Rate and timing) the next sample skips one sequence number, so its `seq` is two above the previous sample's.
- `ts_utc`: host UTC time taken immediately after the HTTP response is received, before parsing. **It is an approximate receive timestamp** including network and scheduling latency, not the sensor's event time.
- `accel` / `gyro`: the six latest values passed through unchanged. Gravity is not subtracted and axes are not rotated. Phyphox documents acceleration in m/s² and gyroscope in rad/s; this remains to be confirmed on the target iPhone.

Repeated identical readings are published as separate samples with distinct `seq`; there is no value-based deduplication.

## Rate and timing

- The poll period is configurable (`PHYPHOX_POLL_INTERVAL_S`, default 0.02 s). It is a **target**, not a guarantee of 50 Hz.
- The loop polls on a fixed deadline grid. When a poll or publish overruns, missed deadlines are skipped and counted, never replayed as a catch-up burst.
- Polling sees only the latest value at each request, so it is not lossless: samples the phone takes between polls are not captured, and no gap-free or sensor-rate claim is made.
- The producer logs the achieved success rate, failed polls and overruns every 10 s, from monotonic time.
- **Outage.** When more than 3 s of receive time separates two consecutive published samples, the producer skips one sequence number before the second one and logs the outage. The worker's existing gap rule then ends the gap-free run, so no inference window joins motion from before and after the outage. Shorter stalls do not break the run: the recordings the LSTM detector was validated on contain stalls of about 1–1.5 s.

## Publishing, retry and security

- Publish to `fall/v1/devices/{device_id}/telemetry` at QoS 1, not retained. The producer never subscribes.
- On an MQTT or socket error the connection is discarded and the **identical** sample (same `boot_id`, `seq`, `ts_utc` and payload) is retried after a fixed delay before any new poll, so QoS 1 redelivery remains idempotent through the existing `(device_id, boot_id, seq)` key.
- The producer's broker identity equals its device ID and may **only write** its own canonical telemetry topic: no reads, no inference publishing. Worker and demo-device ACLs are unchanged.
- Invalid configuration fails before any HTTP or MQTT connection, reporting field names without echoing rejected values.
- Phyphox Remote Access is unauthenticated HTTP and the broker's LAN listener is plaintext MQTT: trusted-LAN development only, non-sensitive test motion only. Real-person capture requires consent and the project's data-retention/privacy policy.

## Acceptance criteria

### Automated/software checks

- Parser accepts the six-buffer response shape and rejects missing, empty, non-numeric, boolean, NaN/Infinity and malformed-JSON responses.
- Parser rejects responses whose `status.measuring` is not `true` (status missing, not an object, `measuring` missing, `false` or non-boolean), and a poll loop fed such a body publishes nothing and consumes no sequence number.
- Mapping produces samples that pass `validate_telemetry_message`, with receive-time `ts_utc`, unchanged axes and the configured device identity.
- Scheduler tests (injected clock) show 20 ms grid polling, skipped missed deadlines, overrun counts and a monotonic-time rate.
- Producer tests show sequence advancing only on acknowledged publish, failed polls consuming no sequence, identical-sample retry, a new boot ID per run, QoS 1 non-retained publishing and no subscription.
- Producer tests show that a gap of more than 3 s between published samples skips exactly one sequence number, that a gap of 3 s or less skips none, and that a publish retry never skips one.
- ACL tests show the producer can only write its own telemetry topic; worker and demo permissions are unchanged.
- Export tests show a stored boot written in the collector CSV format reads back through `digitaltwin-replay` with the same values and spacing.
- The worker, canonical schema, ingest path, windowing and simulator remain unchanged.

### iPhone bench checks (pending until verified on a device)

- Record iOS and Phyphox versions and the experiment used; confirm its buffer names match the six requested.
- Confirm the computer can reach the phone's Remote Access address, including from the Compose container.
- Measure the achieved poll rate and failure/overrun counts over a representative run.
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
