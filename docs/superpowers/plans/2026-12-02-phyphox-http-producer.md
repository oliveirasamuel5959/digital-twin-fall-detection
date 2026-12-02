# Phyphox HTTP Producer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an opt-in Python producer that polls Phyphox iOS Remote Access `/get`, validates six current motion values, timestamps them at host receive time, and publishes canonical MQTT telemetry for the unchanged worker.

**Architecture:** Implement a small `digitaltwin.producers.phyphox` module with a strict pure response parser, bounded stdlib HTTP fetch, injected clock/sleep seams, and an `aiomqtt` QoS 1 producer loop. Add a dedicated `PHYPHOX_` settings model and opt-in Compose profile. Replace capture-only ACL credentials with one producer identity allowed only to publish its canonical telemetry topic; keep worker and simulator ACLs intact. Rewrite the currently untracked root README for Phyphox HTTP Remote Access and actual producer use. Do not edit the worker, canonical telemetry schema, database, or dashboard.

**Tech Stack:** Python 3.13, Pydantic Settings, stdlib `urllib.request`, `asyncio.to_thread`, existing `aiomqtt`, Docker Compose, Mosquitto ACL/password file.

---

## Grounded assumptions and decisions

- The approved design is `docs/superpowers/specs/2026-12-02-phyphox-http-producer-design.md`. The user approved HTTP polling rather than direct Phyphox MQTT batches.
- `src/digitaltwin/schemas/telemetry.py` defines canonical `TelemetrySample`: schema version 1; valid device ID; UUID `boot_id`; non-negative `seq`; aware UTC `ts_utc`; nested finite `accel` and `gyro` vectors. Units are m/s² and rad/s by documentation.
- `src/digitaltwin/topics.py` already provides `telemetry_topic(device_id)`. `src/digitaltwin/ingest.py::validate_telemetry_message` is the canonical topic/payload contract check.
- `src/digitaltwin/simulator/cli.py::_publish` is the MQTT precedent: `aiomqtt.Client`, username set to the device identity, canonical topic helper, `model_dump_json()`, QoS 1, reconnect on `MqttError`/`OSError`.
- The existing worker subscribes to `fall/v1/devices/+/telemetry` and stays unchanged. The producer emits one canonical sample per successful poll.
- `/get` response parsing follows the user-provided shape: `response["buffer"][key]["buffer"][-1]` for each of `accX`, `accY`, `accZ`, `gyroX`, `gyroY`, `gyroZ`.
- Every accepted poll is published, even if the latest values equal the previous poll. No deduplication by values. Because the database deduplicates on `(device_id, boot_id, seq)`, sequence advances after each successful MQTT acknowledgment even when the axis tuple repeats.
- Acceleration is passed through unchanged; do not subtract 9.81 from any axis. The iPhone test must confirm which Phyphox channel is selected, units, axis orientation, and gravity behavior.
- `ts_utc` uses host UTC time immediately after a valid HTTP response is received. It includes network/scheduling latency and is not sensor event time. README and Phase 6/7 docs must say so.
- Poll period is 20 ms as a target only; report measured successful polling rate and failures/overruns. Do not claim guaranteed 50 Hz or lossless sensor-rate acquisition.
- Existing `README.md` is untracked and contains the earlier inaccurate direct MQTT instructions; replace its contents with the corrected HTTP flow. Preserve other uncommitted changes, including Phase 6/7 spec rename/edits and `docs/research/`.
- A local ignored `.env` and generated ignored `docker/mosquitto/passwd` already exist. Do not overwrite or regenerate either during implementation. Never print their secret contents. Explain credential updates and require separate user approval before regenerating the existing password file.
- Mosquitto ACL is static and password generation currently handles worker, simulator, raw Phyphox publisher, and capture subscriber. Remove only the two capture-stage identities/rules and replace them with a producer identity for `phyphox-iphone-01`; preserve worker/demo ACLs.
- Reuse the `Settings` / `SimulatorConfig` patterns, but avoid putting producer-only settings into worker `Settings`. Add a small `PhyphoxSettings` class with `PHYPHOX_` prefix. Required fields: `base_url`, `device_id`, `poll_interval_s`, `http_timeout_s`, `mqtt_host`, `mqtt_port`, `mqtt_username`, `mqtt_password`. The MQTT username defaults to the device ID; credentials are not allowed to be empty at producer startup.

## File map

- Create `src/digitaltwin/producers/__init__.py` and `src/digitaltwin/producers/phyphox.py`: parser, HTTP fetch helper, settings, poll loop, rate/failure logging, canonical sample publishing.
- Create `tests/test_phyphox_producer.py`: strict parsing, telemetry mapping, loop scheduling/identity/retry, and publisher behavior.
- Modify `pyproject.toml`: add `digitaltwin-phyphox` console entry point; no new HTTP library dependency.
- Modify `.env.example`: replace `PHYPHOX_CAPTURE_*` variables with `PHYPHOX_BASE_URL`, `PHYPHOX_DEVICE_ID`, `PHYPHOX_POLL_INTERVAL_S`, `PHYPHOX_HTTP_TIMEOUT_S`, `PHYPHOX_MQTT_USERNAME`, and `PHYPHOX_MQTT_PASSWORD`; preserve unrelated entries.
- Modify `docker/mosquitto/acl.conf`: remove raw-topic phone/capture blocks and add producer write-only access to the configured canonical device telemetry topic.
- Modify `scripts/gen-mosquitto-auth.sh`: remove capture account entries and provision the Phyphox producer identity alongside worker/demo, without printing passwords.
- Modify `docker-compose.yaml`: add an opt-in `phyphox` profile with the producer service, phone base URL, poll settings, MQTT host/port, and producer credentials.
- Rewrite root `README.md`: actual Phyphox HTTP Remote Access setup and producer invocation, timestamp/rate caveats, trusted-LAN warning, how to verify database/Grafana results.
- Modify `spec/05-phyphox-mqtt-source.md`, `spec/06-end-to-end-verification.md`, and `spec/README.md`: replace batch bridge semantics with HTTP polling, receive-time timestamps, one canonical sample per poll, and explicitly approximate/lossy timing.
- Modify `CONTEXT.md`, `data_flow.md`: add Phyphox HTTP → producer → canonical MQTT source flow and broaden Device's description. `state_machines.md` needs no change because this design adds no persistent lifecycle state.
- Do not modify the worker, `src/digitaltwin/ingest.py`, canonical telemetry schema, database models, or dashboard code.

## Task 1: Define producer contracts, then prove parser behavior (TDD)

**Files:**
- Create: `src/digitaltwin/producers/__init__.py`
- Create: `src/digitaltwin/producers/phyphox.py`
- Test: `tests/test_phyphox_producer.py`

### Contract

The module public contract is:

```python
AXIS_BUFFER_KEYS: tuple[str, ...]

@dataclass(frozen=True)
class AxisReading:
    accel_x: float
    accel_y: float
    accel_z: float
    gyro_x: float
    gyro_y: float
    gyro_z: float

class PhyphoxSettings(BaseSettings):
    model_config: SettingsConfigDict  # env_prefix="PHYPHOX_", env_file=".env", extra="ignore"
    base_url: str                     # required HTTP(S) Remote Access URL
    device_id: str                    # default "phyphox-iphone-01"
    poll_interval_s: float            # default 0.02, must be > 0
    http_timeout_s: float             # default 1.0, must be > 0
    mqtt_host: str                    # default "localhost"
    mqtt_port: int                    # default 1883
    mqtt_username: str                # default equals device_id
    mqtt_password: str                # required non-empty for authenticated broker

def parse_get_response(payload: bytes | str | Mapping[str, object]) -> AxisReading:
    """Return six latest finite numeric values; raise ValueError on malformed/missing/empty data."""

def make_telemetry_sample(
    reading: AxisReading, *, device_id: str, boot_id: UUID, seq: int, received_at: datetime
) -> TelemetrySample:
    """Map latest values unchanged to canonical sample with aware UTC receive time."""

def build_get_url(base_url: str) -> str:
    """Return URL for /get with the six exact buffer query names."""
```

Private HTTP, scheduling, and MQTT functions remain internal and receive injectable dependencies in tests where time/network behavior must be deterministic.

- [x] **Step 1: Define contract-only module types**

Create `producers/__init__.py` and the `AxisReading` dataclass plus constants/type-level settings contract in `phyphox.py`, without parser or producer behavior. Keep the module importable. Use existing Pydantic Settings conventions. Set MQTT username default from device ID in a settings validator/model validator and reject blank MQTT password.

- [x] **Step 2: Verify contract imports**

Run: `uv run python -c "from digitaltwin.producers.phyphox import AxisReading, PhyphoxSettings; print('producer contract imports')"`
Expected: `producer contract imports`.

- [x] **Step 3: Write a valid response parser test**

In `tests/test_phyphox_producer.py`, create a fixture shaped like the user's snippet:

```python
VALID_GET = {
    "buffer": {
        "accX": {"buffer": [1.25]},
        "accY": {"buffer": [-2.5]},
        "accZ": {"buffer": [9.75]},
        "gyroX": {"buffer": [0.1]},
        "gyroY": {"buffer": [-0.2]},
        "gyroZ": {"buffer": [0.3]},
    }
}
```

Assert parsed values equal the six final buffer entries and preserve acceleration values exactly, including `accel_y=-2.5` without any gravity correction.

- [x] **Step 4: Run the parser test and verify RED**

Run: `uv run pytest tests/test_phyphox_producer.py::test_parser_uses_latest_value_from_each_required_buffer -q`
Expected: FAIL because `parse_get_response` does not exist yet, not because of test setup.

- [x] **Step 5: Implement minimal strict parser**

`parse_get_response` decodes bytes/string JSON, requires a top-level `buffer` mapping, requires each exact axis key and non-empty nested `buffer` list, and reads only the last item. Reject bools, strings, `None`, NaN, and ±Infinity. Never default missing channels to zero.

- [x] **Step 6: Verify parser GREEN and rejection cases**

Run: `uv run pytest tests/test_phyphox_producer.py -q`
Expected: valid latest values pass; parametrized tests reject missing top-level buffer, each missing key, missing nested key, empty list, null, bool, string, malformed JSON, NaN, Infinity, and -Infinity.

## Task 2: Map successful readings to canonical telemetry (TDD)

**Files:**
- Modify: `src/digitaltwin/producers/phyphox.py`
- Test: `tests/test_phyphox_producer.py`

- [x] **Step 1: Write a failing mapping test**

With fixed UTC datetime, UUID, device ID, and sequence, assert `make_telemetry_sample` sets schema version 1, identity, receive timestamp, and exact nested axes. Assert `TelemetrySample.model_validate_json(sample.model_dump_json()) == sample` and `validate_telemetry_message(telemetry_topic(device_id), sample.model_dump_json()) == sample`.

- [x] **Step 2: Run to confirm RED**

Run: `uv run pytest tests/test_phyphox_producer.py::test_mapping_builds_canonical_sample_at_receive_time -q`
Expected: FAIL because the mapping function does not exist.

- [x] **Step 3: Implement only the mapping function**

Construct existing `AxisVector` and `TelemetrySample`; do not transform units or axes. Require aware UTC receive time; use existing validators.

- [x] **Step 4: Verify GREEN and invalid mappings**

Run focused mapping tests. Add cases for bad device ID, negative sequence, naive datetime, and non-UTC offset; expected `ValidationError`/`ValueError`, no sample produced.

## Task 3: Settings and `/get` URL contract (TDD)

**Files:**
- Modify: `src/digitaltwin/producers/phyphox.py`
- Test: `tests/test_phyphox_producer.py`

- [x] **Step 1: Write settings and URL tests**

Assert `_env_file=None` defaults: `device_id="phyphox-iphone-01"`, `mqtt_username == device_id`, `poll_interval_s == 0.02`, timeout is positive, MQTT port is 1883. Assert HTTP base URL must include `http` or `https`, strip trailing slash, and `build_get_url("http://192.168.0.11:8080")` ends with `/get?accX&accY&accZ&gyroX&gyroY&gyroZ`. Empty MQTT password, malformed scheme, zero/negative interval and non-positive timeout fail configuration.

- [x] **Step 2: Run tests to confirm RED**

Run focused settings/URL tests. Expected failures should identify missing validators or builder only.

- [x] **Step 3: Implement settings and URL builder**

Use a separate `PhyphoxSettings` with `PHYPHOX_` prefix; do not change worker `Settings`. Validate `device_id` with `validate_device_id`. Use `urllib.parse`/a stable query encoding that preserves Phyphox's flag-style `?accX&accY...` query format. Reject URL userinfo, fragments, and non-HTTP(S) schemes; query credentials remain separate MQTT config.

- [x] **Step 4: Verify GREEN**

Run focused settings/URL tests. Expected all pass; no dependency or lockfile change.

## Task 4: Bounded HTTP fetch and poll scheduler (TDD)

**Files:**
- Modify: `src/digitaltwin/producers/phyphox.py`
- Test: `tests/test_phyphox_producer.py`

- [x] **Step 1: Write fetch failure tests**

Test an injected fetch function returning a response shaped like `VALID_GET`; test timeout/network/HTTP error, invalid JSON, and invalid buffer response cases produce a failed poll and no telemetry. Do not make unit tests contact a real phone.

- [x] **Step 2: Verify RED**

Run focused fetch tests and confirm missing fetch/poll implementation is the failure.

- [x] **Step 3: Implement bounded fetch**

Use `urllib.request.urlopen` inside a synchronous helper and run it with `asyncio.to_thread`. Pass `http_timeout_s`, close the response via context manager, and cap bytes read at 1 MiB plus one sentinel byte; reject oversized responses. Convert HTTP/network/timeout/parse/validation errors into a failed poll while logging a concise reason without body values or credentials.

- [x] **Step 4: Verify fetch tests GREEN**

Run focused fetch tests; valid fixture yields `AxisReading`, every failure publishes nothing.

- [x] **Step 5: Write scheduler timing test before loop implementation**

Inject monotonic clock and sleeper. Simulate an HTTP call longer than 20 ms and assert scheduler skips missed deadlines rather than immediately issuing catch-up polls. Assert successful duplicate-axis readings still both produce samples and rate uses monotonic elapsed time.

- [x] **Step 6: Verify RED, implement minimal scheduler, then GREEN**

Implement an async deadline-based poll loop with 20 ms default period; increment success/failure/overrun counters and periodically log measured successful poll rate. Record `received_at=datetime.now(UTC)` immediately after each successful HTTP response is received (before parsing). Never call `datetime.now` for a failed response. Do not deduplicate values.

## Task 5: QoS 1 MQTT publishing, identity, and retry (TDD)

**Files:**
- Modify: `src/digitaltwin/producers/phyphox.py`
- Test: `tests/test_phyphox_producer.py`

- [x] **Step 1: Write publisher/identity tests**

Use a fake MQTT client recording publish effects. Assert canonical telemetry topic, QoS 1, non-retained publish, and valid `TelemetrySample` output. Assert the producer does not subscribe. Assert every successful poll gets the next sequence even when values are identical; a failed fetch does not consume sequence; a failed publish retries exactly the same `boot_id`, `seq`, timestamp, and payload before later polling; a new process/run gets a new boot UUID.

- [x] **Step 2: Verify RED**

Run focused publisher tests; expected missing producer runtime behavior.

- [x] **Step 3: Implement producer run lifecycle**

Create one `uuid4()` boot ID per process. Start `seq=0`. On successful HTTP response, parse and construct the sample using receive time; publish QoS 1 to `telemetry_topic(device_id)` using `aiomqtt.Client` with username defaulting to `device_id`, password from settings, and `max_concurrent_outgoing_calls=1` if supported by the installed version. Increment sequence only after publish acknowledgement. On `MqttError`/`OSError`, reconnect with bounded delay and retry the same sample before a new poll; do not silently drop it or renumber. HTTP failures are counted and skipped without consuming sequence.

- [x] **Step 4: Verify GREEN**

Run focused producer tests; assert same identity on publish retry, monotonic sequence on successful polls, no sample for invalid poll, and QoS 1 canonical topic.

## Task 6: CLI and package entry point

**Files:**
- Modify: `src/digitaltwin/producers/phyphox.py`
- Modify: `pyproject.toml`
- Test: `tests/test_phyphox_producer.py`

- [x] **Step 1: Write CLI contract test**

Assert `main(["--help"])` exits 0 and prints a concise description, but use environment configuration rather than inventing CLI flags. Assert invalid settings fail before HTTP or MQTT connection creation.

- [x] **Step 2: Verify RED**

Run focused CLI test and confirm expected entry point/module is absent.

- [x] **Step 3: Add console script**

Add `digitaltwin-phyphox = "digitaltwin.producers.phyphox:main"`. `main()` configures logging, constructs `PhyphoxSettings`, and runs the async producer loop. No new HTTP dependency.

- [x] **Step 4: Verify GREEN**

Run the CLI test and `uv run digitaltwin-phyphox --help`; expected help, exit code 0. Confirm `uv.lock` needs no change because only stdlib urllib is added.

## Task 7: Replace raw-capture ACL identities with producer-only telemetry ACL

**Files:**
- Modify: `docker/mosquitto/acl.conf`
- Modify: `scripts/gen-mosquitto-auth.sh`
- Modify: `.env.example`
- Modify: `tests/test_phyphox_acl.py`

- [ ] **Step 1: Change ACL tests first**

Assert `phyphox-iphone-01` has exactly `("write", "fall/v1/devices/phyphox-iphone-01/telemetry")`; assert no read permission or inference publish. Assert `phyphox-capture` has no block, and existing worker/demo rules remain unchanged. Run focused tests and verify failure against current raw-topic ACLs.

- [ ] **Step 2: Update ACL, env template, and auth generator**

Remove raw-batch phone and capture blocks; add the single producer-only canonical telemetry ACL. Replace `PHYPHOX_CAPTURE_*` in `.env.example` with:

```dotenv
PHYPHOX_BASE_URL=http://192.168.0.11:8080
PHYPHOX_DEVICE_ID=phyphox-iphone-01
PHYPHOX_POLL_INTERVAL_S=0.02
PHYPHOX_HTTP_TIMEOUT_S=1.0
PHYPHOX_MQTT_USERNAME=phyphox-iphone-01
PHYPHOX_MQTT_PASSWORD=replace-with-a-local-phyphox-password
```

The URL is illustrative only; README must tell the user to enter the address displayed by Phyphox Remote Access. Update `scripts/gen-mosquitto-auth.sh` to remove capture user/password generation and include the producer account alongside worker/demo, using the same `PHYPHOX_MQTT_USERNAME` / `PHYPHOX_MQTT_PASSWORD` names. Do not run it because it recreates the existing password file.

- [ ] **Step 3: Verify ACL tests and shell syntax**

Run `uv run pytest tests/test_phyphox_acl.py -q` and `bash -n scripts/gen-mosquitto-auth.sh`; expected all pass.

## Task 8: Add the opt-in Compose producer service

**Files:**
- Modify: `docker-compose.yaml`

- [ ] **Step 1: Add a profile-gated service**

Add service `phyphox-producer`, `profiles: ["phyphox"]`, build existing app image, depend on healthy Mosquitto, execute `digitaltwin-phyphox`, set the phone URL from `PHYPHOX_BASE_URL`, set producer interval/timeout/device/credentials, set MQTT host `mosquitto` and port `1883`, and restart `unless-stopped`. Do not modify worker/simulator service configuration or use `container_name`.

- [ ] **Step 2: Validate Compose profile without exposing environment values**

Run `docker compose --profile phyphox config --quiet` (do not print the rendered config because it contains interpolated credentials). Then inspect service names and profile mapping using Compose's JSON output piped directly to a Python assertion that prints only boolean results, never variable values. Expected: config exits 0, `phyphox-producer` belongs to the `phyphox` profile, and it targets `mosquitto:1883`.

## Task 9: Rewrite README for Phyphox HTTP Remote Access

**Files:**
- Replace: `README.md`

- [ ] **Step 1: Document the real data path and prerequisites**

Describe iPhone Phyphox Remote Access HTTP `/get` → Python producer → canonical MQTT telemetry → existing worker → PostgreSQL/Grafana. State that HTTP Remote Access is unauthenticated, only use a trusted LAN, no bridge data is stored by the producer, and the simulator stays available for deterministic checks.

- [ ] **Step 2: Document local environment and broker startup**

Explain `PHYPHOX_BASE_URL` must equal the HTTP address shown in the Phyphox Remote Access view, and use the exact six query keys. Explain producer ID/password and Compose profile command. Do not show credentials in shell history/output. State that the existing `.env` may need manual edits and no local settings were changed by this task.

- [ ] **Step 3: State poll and motion semantics**

Document that all six buffers must exist and be non-empty; missing/invalid values reject a poll, never become zeros; acceleration is forwarded unchanged including gravity; timestamp is approximate host HTTP response receive time; 20 ms is target only; achieved polling rate is measured; repeated latest values are still published; no sensor-time, gap-free, or 50 Hz guarantee is made.

- [ ] **Step 4: Document run and troubleshooting**

Provide `docker compose --profile phyphox up -d phyphox-producer`, logs, query snippets to inspect persisted samples, Grafana time range guidance, Remote Access enablement, IP reachability, auth, broker logs, and host firewall limits. Do not claim actual iPhone units/rate were verified until manual smoke test.

## Task 10: Update Phase 6/7 specifications and project data-flow docs

**Files:**
- Modify: `spec/05-phyphox-mqtt-source.md`
- Modify: `spec/06-end-to-end-verification.md`
- Modify: `spec/README.md`
- Modify: `data_flow.md`

- [ ] **Step 1: Update Phase 6 from batch bridge to HTTP producer**

Replace raw Phyphox batch/raw-topic contract with HTTP `/get` polling of six named buffers; document all-six strict validation, process boot/sequence, approximate receive-time UTC timestamp, QoS 1 canonical telemetry publish, no gravity subtraction, no zero fallback, opt-in producer profile, and measured rate instead of guaranteed 50 Hz. Keep ESP32 deferred and manual iPhone validation pending.

- [ ] **Step 2: Update Phase 7 and index status**

Phase 7 acceptance covers running the HTTP producer profile, confirming persisted rows, exercising missing-axis/invalid-response handling and broker outage/retry, and observing results in Grafana. Preserve simulator checks and real-model artifact gate. Keep seven phase links valid; state Phase 6 producer is implemented in software but live iPhone verification is pending.

- [ ] **Step 3: Update data flow and context**

Change `data_flow.md` to show Phyphox HTTP source → producer → canonical telemetry MQTT → existing worker/persistence. Update the existing Device glossary definition in `CONTEXT.md` to include a phone running Phyphox along with simulator and deferred ESP32, using the existing canonical term “Device.” Do not edit `state_machines.md`; no persisted state machine is added.

- [ ] **Step 4: Verify docs consistency**

Check every `spec/README.md` relative Markdown link resolves; verify Phase 6/7 labels are consistent; grep changed docs/README for obsolete raw batch topic, capture subscriber, and MQTT-JSON phone publishing; confirm all describe receive time as approximate. Confirm `src/digitaltwin/worker.py`, `ingest.py`, and `schemas/telemetry.py` are unchanged.

## Task 11: Final verification and safe local credential handoff

**Files:**
- Verify only except any focused corrections.

- [ ] **Step 1: Run focused producer and ACL tests**

Run `uv run pytest tests/test_phyphox_producer.py tests/test_phyphox_acl.py -q`; expected parser, config, mapping, loop, publish/retry, and ACL tests pass without iPhone or broker.

- [ ] **Step 2: Run full checks**

Run:

```bash
uv run pytest
uv run ruff check .
bash -n scripts/gen-mosquitto-auth.sh
docker compose --profile phyphox config --quiet
git diff --check
```

Expected: all tests pass, Ruff reports no findings, Compose resolves, shell syntax passes, and no whitespace errors occur.

- [ ] **Step 3: Preserve local credentials and report outstanding setup**

Before any password generator invocation, check only presence (`test -f .env`, `test -f docker/mosquitto/passwd`) and do not read/print contents. Do not run `scripts/gen-mosquitto-auth.sh` because it recreates the existing populated password file. Tell the user the producer identity must be added to their local password file using a safe merge or explicitly approved regeneration before live publishing can authenticate. Keep `.env` and password file unchanged unless separate permission is granted.

- [ ] **Step 4: Report device verification separately**

Report code tests separately from live phone checks. On the iPhone, verify Remote Access, all six buffer names, channel units/axes, approximate receive-time behavior, achieved poll rate, at-rest gravity magnitude, persisted rows, and Grafana display. Mark these manual checks pending until actually run.

## Acceptance coverage

- [ ] `/get` parser strictly requires all six latest finite numeric buffers; no zero fallback.
- [ ] Acceleration is passed through unchanged; no fixed-axis gravity subtraction.
- [ ] Each successful poll maps to canonical `TelemetrySample`, timestamped at host UTC response receipt and explicitly approximate.
- [ ] Polling targets 20 ms but reports achieved rate and does not claim guaranteed sensor rate or losslessness.
- [ ] Repeated axis values are published as separate successful polls with distinct sequence values; failed poll consumes no sequence.
- [ ] Canonical messages publish QoS 1 to the configured device telemetry topic; worker schema/consumer remain unchanged.
- [ ] Producer retries a failed MQTT publish using the identical sample identity.
- [ ] Producer ACL grants only write to its configured canonical telemetry topic; no reads or inference writes.
- [ ] Compose profile is opt-in; simulator behavior remains unchanged.
- [ ] README accurately describes Phyphox Remote Access HTTP, receive-time timestamp caveat, approximate polling, and trusted-LAN limitation.
- [ ] Existing local `.env` and generated password file are untouched absent separate user approval.
- [ ] Full automated suite passes; live iPhone validation is reported as pending unless personally verified.
