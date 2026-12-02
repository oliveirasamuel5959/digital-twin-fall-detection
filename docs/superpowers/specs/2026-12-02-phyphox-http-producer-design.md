# Phyphox HTTP Producer for iOS

**Status:** Approved design; implementation plan pending review.

## Context

The user supplied working example code that polls Phyphox Remote Access at `/get` for the latest values of `accX`, `accY`, `accZ`, `gyroX`, `gyroY`, and `gyroZ`. This differs from the earlier raw-MQTT batch design. The project already has a canonical single-sample telemetry contract and worker, so the selected approach is a Python producer that polls HTTP and publishes that contract to the existing MQTT topic. The worker remains unchanged.

## User-confirmed behavior

- Poll `http://<phone-host>:<port>/get?accX&accY&accZ&gyroX&gyroY&gyroZ`; configurable base URL; target interval 20 ms (50 Hz target), with measured rate reported and no guarantee of cadence.
- Require all six requested buffers to be present, non-empty, numeric, and finite. Reject an invalid poll; never substitute zero.
- Preserve all three acceleration values as returned. Do not subtract 9.81 from any axis. Verify on the phone that the selected Phyphox acceleration channel includes gravity and is in m/s²; verify gyroscope rad/s.
- `ts_utc` is host UTC time when an HTTP response is received. It is an approximate poll/receive timestamp with HTTP/scheduling latency, not original sensor event time. README and phase specs must say so.
- Publish every successful poll, including repeated axis tuples, with a new per-process sequence. Use one UUID boot ID per producer process. The producer's device ID is `phyphox-iphone-01` unless overridden by configuration matching the schema.
- Publish one canonical `TelemetrySample` JSON per successful poll at QoS 1 to `fall/v1/devices/{device_id}/telemetry`; existing worker persists and processes it.
- Producer is opt-in in Compose. Simulator remains the deterministic test source. ESP32 is deferred.
- Replace incorrect root README capture-first/MQTT-phone instructions with Phyphox HTTP Remote Access setup and producer usage. There is no tracked root README currently; the existing root README is untracked and contains the old capture steps, so replace its content rather than leaving contradictory instructions.
- Existing `.env` and `docker/mosquitto/passwd` are present and ignored. Do not overwrite or regenerate either during implementation without user authorization. Update tracked `.env.example`, ACL, password script, and README; explain that the user must safely configure local credentials and regenerate the password file.

## Architecture

```text
iPhone Phyphox Remote Access HTTP /get
    → opt-in Python producer (20 ms target; strict six-axis validation)
    → canonical TelemetrySample JSON at QoS 1
    → Mosquitto `fall/v1/devices/phyphox-iphone-01/telemetry`
    → existing worker (unchanged) → PostgreSQL → predictions/outbox → Grafana
```

Implement a focused module under `src/digitaltwin/producers/phyphox.py` with a pure `/get` payload parser, a blocking HTTP fetch using `urllib.request` called through `asyncio.to_thread`, a monotonic deadline-based poll loop, and an injectable MQTT publisher seam. No new HTTP dependency is needed. A `PhyphoxSettings` class uses a dedicated `PHYPHOX_` prefix for the phone base URL, device ID, poll interval, and HTTP timeout; MQTT host/port/producer credentials are configured explicitly without changing worker settings.

The producer parses `response["buffer"][name]["buffer"][-1]` as shown in the user's snippet. It rejects non-2xx responses, timeout/connection errors, invalid JSON, missing structure, any missing or empty channel, bool/string/null values, and non-finite numbers. It uses no `safe_get` fallback. For each valid poll it creates a TelemetrySample with schema version 1, configured device ID, the process's UUID boot ID, next sequence, current UTC receive timestamp, raw acceleration axes unchanged, and raw gyro axes. It publishes at QoS 1; a transient publish failure retries the same sample identity before polling again. It reports achieved poll rate and failure counts, and skips missed deadlines rather than creating catch-up bursts.

The producer MQTT identity can write only its canonical telemetry topic and cannot read telemetry or write inference. The obsolete capture-only ACL identities and `PHYPHOX_CAPTURE_*` variables are removed. Phyphox Remote Access is unauthenticated HTTP and the broker is plaintext MQTT; README limits both to a trusted LAN and non-sensitive development captures.

## Files and responsibilities

- `src/digitaltwin/producers/phyphox.py` and `__init__.py`: parser, HTTP fetch/poll loop, telemetry construction, QoS 1 publish lifecycle.
- `tests/test_phyphox_producer.py`: tests-first parser, sample mapping, loop sequencing, rate reporting, and MQTT publishing with fake HTTP/publisher seams; fixture mirrors only the user-supplied response shape.
- `src/digitaltwin/config.py` or a small dedicated producer settings module: choose a separate `PHYPHOX_` prefix without altering worker config.
- `pyproject.toml`: producer console script.
- `docker/mosquitto/acl.conf`, `scripts/gen-mosquitto-auth.sh`, `.env.example`: replace raw-batch phone/capture ACLs with producer-only canonical telemetry permission and its credentials.
- `docker-compose.yaml`: add an opt-in `phyphox` producer profile; keep worker and simulator service behavior unchanged.
- `README.md`: replace old direct-MQTT phone instructions with HTTP Remote Access URL setup, environment variables, launch command, validation/error behavior, and timestamp/rate/security caveats.
- `spec/05-phyphox-mqtt-source.md`, `spec/06-end-to-end-verification.md`, `spec/README.md`: update the already-uncommitted Phyphox phase docs from raw MQTT bridge/batches to HTTP polling producer, receive-time timestamp semantics, and canonical MQTT publishing.
- `CONTEXT.md`, `data_flow.md`: add Phyphox HTTP → producer → canonical MQTT source flow. `state_machines.md` needs no change because this design adds no persistent lifecycle state; boot identity is process-scoped.

## Error and time semantics

- HTTP errors, timeouts, JSON parse errors, missing channels, empty buffers, invalid value types, or non-finite values reject that poll and publish nothing. Log concise diagnostics without dumping raw motion values or credentials.
- Poll timestamps are generated at response receipt with aware UTC host time; this is explicitly approximate, not true sensor event time.
- A successful poll gets the next sequence. A failed poll does not consume sequence. Each new producer process has a new boot UUID. If MQTT publish fails after sample creation, retry that exact sample so QoS 1 redelivery remains idempotent.
- Repeated latest-value responses are still published by design; no value-based deduplication is used because unchanged readings are legitimate measurements.
- The 20 ms interval is a target. Report measured achieved rate, request failures and scheduler overruns. Never claim lossless sensor-rate capture, resample, or infer a sensor timestamp from the response.

## Verification

- TDD parser tests: valid six-channel response maps exact axes; missing keys, missing/empty buffers, null/string/bool, NaN and ±Infinity fail with no fallback.
- Sample tests: values preserve acceleration including gravity, schema/topic/device identity are correct, UTC timestamp is aware, boot ID stays fixed within one run, sequence starts at zero and increments only for successful polls.
- Loop tests with injected HTTP fetch, MQTT publisher, clock and sleep: polls target 20 ms, report measured rate, skip catch-up bursts after an overrun, publish identical tuples as separate samples, failed poll leaves sequence unchanged, and publish retry reuses the same sample identity.
- MQTT tests assert canonical topic, QoS 1 and no subscription behavior; `validate_telemetry_message(topic, payload)` accepts output.
- ACL tests assert producer can write only its own telemetry topic and cannot read or write inference; existing worker/demo permissions remain intact.
- Run `uv run pytest`, `uv run ruff check .`, `bash -n scripts/gen-mosquitto-auth.sh`, and `docker compose --profile phyphox config --quiet`.
- Do not run `scripts/gen-mosquitto-auth.sh` in the automated implementation without first preserving the existing ignored password file and obtaining explicit approval to overwrite it. Manual user setup remains required.
- Manual iPhone smoke test: enable Phyphox Remote Access, set the phone URL in local `.env`, start the opt-in producer, confirm telemetry rows arrive, observe achieved poll rate, and confirm the at-rest acceleration magnitude is about 9.81 m/s² when the phone orientation puts gravity on a measured axis. Report that timestamps are host receive times, not sensor event times.
