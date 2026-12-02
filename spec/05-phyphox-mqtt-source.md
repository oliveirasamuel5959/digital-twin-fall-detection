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
- HTTP errors, timeouts, connection failures, bodies over 1 MiB and invalid JSON also reject the poll.
- The base URL must be `http` or `https` with a host and must not contain credentials, a query or a fragment.

## Canonical mapping

For each successful poll the producer emits one `TelemetrySample`:

- `device_id`: configured stable identity (default `phyphox-iphone-01`) meeting the existing device-ID rules. Never a person's name, Apple ID, phone name or IP address.
- `boot_id`: one random UUID per producer process. A restart starts a new boot.
- `seq`: starts at 0 and advances by one after each broker-acknowledged publish. A rejected poll consumes no sequence number.
- `ts_utc`: host UTC time taken immediately after the HTTP response is received, before parsing. **It is an approximate receive timestamp** including network and scheduling latency, not the sensor's event time.
- `accel` / `gyro`: the six latest values passed through unchanged. Gravity is not subtracted and axes are not rotated. Phyphox documents acceleration in m/s² and gyroscope in rad/s; this remains to be confirmed on the target iPhone.

Repeated identical readings are published as separate samples with distinct `seq`; there is no value-based deduplication.

## Rate and timing

- The poll period is configurable (`PHYPHOX_POLL_INTERVAL_S`, default 0.02 s). It is a **target**, not a guarantee of 50 Hz.
- The loop polls on a fixed deadline grid. When a poll or publish overruns, missed deadlines are skipped and counted, never replayed as a catch-up burst.
- Polling sees only the latest value at each request, so it is not lossless: samples the phone takes between polls are not captured, and no gap-free or sensor-rate claim is made.
- The producer logs the achieved success rate, failed polls and overruns every 10 s, from monotonic time.

## Publishing, retry and security

- Publish to `fall/v1/devices/{device_id}/telemetry` at QoS 1, not retained. The producer never subscribes.
- On an MQTT or socket error the connection is discarded and the **identical** sample (same `boot_id`, `seq`, `ts_utc` and payload) is retried after a fixed delay before any new poll, so QoS 1 redelivery remains idempotent through the existing `(device_id, boot_id, seq)` key.
- The producer's broker identity equals its device ID and may **only write** its own canonical telemetry topic: no reads, no inference publishing. Worker and demo-device ACLs are unchanged.
- Invalid configuration fails before any HTTP or MQTT connection, reporting field names without echoing rejected values.
- Phyphox Remote Access is unauthenticated HTTP and the broker's LAN listener is plaintext MQTT: trusted-LAN development only, non-sensitive test motion only. Real-person capture requires consent and the project's data-retention/privacy policy.

## Acceptance criteria

### Automated/software checks (implemented)

- Parser accepts the six-buffer response shape and rejects missing, empty, non-numeric, boolean, NaN/Infinity and malformed-JSON responses.
- Mapping produces samples that pass `validate_telemetry_message`, with receive-time `ts_utc`, unchanged axes and the configured device identity.
- Scheduler tests (injected clock) show 20 ms grid polling, skipped missed deadlines, overrun counts and a monotonic-time rate.
- Producer tests show sequence advancing only on acknowledged publish, failed polls consuming no sequence, identical-sample retry, a new boot ID per run, QoS 1 non-retained publishing and no subscription.
- ACL tests show the producer can only write its own telemetry topic; worker and demo permissions are unchanged.
- The worker, canonical schema, ingest path, windowing and simulator remain unchanged.

### iPhone bench checks (pending until verified on a device)

- Record iOS and Phyphox versions and the experiment used; confirm its buffer names match the six requested.
- Confirm the computer can reach the phone's Remote Access address, including from the Compose container.
- Measure the achieved poll rate and failure/overrun counts over a representative run.
- At rest, confirm acceleration magnitude is about 9.81 m/s² and identify the axis carrying gravity for the chosen orientation; confirm gyroscope rad/s semantics.
- Confirm rows persist with one `boot_id` and increasing `seq`, and the dashboard shows the device.
- Test foreground/screen-lock behaviour and a producer restart (new boot, no window across it).
- Do not mark the live-source bench acceptance complete until these checks pass. ESP32/MPU6050 support remains deferred to a future phase.
