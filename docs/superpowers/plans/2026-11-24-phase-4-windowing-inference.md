# Phase 4 Windowing and Inference Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Process persisted telemetry into contiguous inference windows, produce clearly test-only demo predictions, and publish predictions through an atomic, retryable MQTT outbox.

**Architecture:** Keep windowing pure and independent of storage/MQTT. Define a detector boundary and deterministic demo implementation; make real mode fail fast because no model artifact/manifest/runtime contract is supplied. Use async repositories for recovery and atomic prediction/outbox persistence, and extend the current worker to recover windows and drain QoS 1 publications.

**Tech Stack:** Python 3.13, Pydantic 2, SQLAlchemy asyncio, PostgreSQL, aiomqtt 2, pytest/pytest-asyncio, Ruff, `uv`.

---

## Scope and constraints

- Follow `docs/superpowers/specs/2026-11-24-phase-4-windowing-inference-design.md` and `spec/03-windowing-and-inference.md`.
- Do not invent a real-model manifest, artifact format, preprocessing contract, or runtime. `model_mode="real"` must raise an actionable configuration error at worker startup and must never fall back to demo.
- Keep all telemetry, prediction, and outbox history; do not add cleanup/retention jobs.
- Preserve the existing schema unless a proven Phase 4 requirement needs a migration. Prediction and outbox ORM records already exist in `src/digitaltwin/models/prediction.py` and `src/digitaltwin/models/outbox.py`.
- Existing tests use a dedicated PostgreSQL database from `TEST_DATABASE_URL` (`tests/conftest.py:15-32`). Repository tests require that DB; pure window/detector tests must not.

## File map

- Create `src/digitaltwin/windowing.py`: immutable complete window representation and pure contiguous/non-overlapping window formation.
- Create `src/digitaltwin/detectors.py`: detector protocol/output contract, deterministic demo detector, and mode factory that rejects unavailable real mode.
- Create `src/digitaltwin/repositories/inference_repository.py`: persisted-sample recovery queries, transactional prediction/outbox insertion, pending outbox reads, and delivery/failure bookkeeping.
- Create `src/digitaltwin/publisher.py`: one-message QoS 1 publication and acknowledgment bookkeeping.
- Modify `src/digitaltwin/worker.py`: startup recovery, persist-before-infer processing, pending outbox drain, and reconnect behavior.
- Modify `src/digitaltwin/config.py`: validate real-mode/startup requirements only as needed; retain the existing demo/window defaults.
- Modify `compose.yaml`: keep the Phase 4 worker configuration aligned with settings and remove the Phase 3-only comment.
- Create `tests/test_windowing.py`, `tests/test_detectors.py`, `tests/test_inference_repository.py`, and `tests/test_publisher.py`; extend `tests/test_config.py` and add worker orchestration tests in `tests/test_worker.py`.
- Modify `data_flow.md`, `state_machines.md`, and `docs/superpowers/plans/2026-11-23-fall-detection-mvp.md` to reflect verified Phase 4 behavior.
- Do not change Alembic migrations unless tests reveal a required persistent field/constraint is missing. If changed, add a new migration; never rewrite `0001_initial.py` after it has been applied.

## Implementation tasks

### Task 1: Define the window and detector contracts

**Files:**
- Create: `src/digitaltwin/windowing.py`
- Create: `src/digitaltwin/detectors.py`

- [ ] **Step 1: Define only public types and signatures**

In `windowing.py`, define a frozen `InferenceWindow` dataclass with:

```python
@dataclass(frozen=True)
class InferenceWindow:
    device_id: str
    boot_id: UUID
    samples: tuple[TelemetrySampleRecord, ...]

    @property
    def start_seq(self) -> int: ...
    @property
    def end_seq(self) -> int: ...
    @property
    def start_time(self) -> datetime: ...
    @property
    def end_time(self) -> datetime: ...
    def to_feature_matrix(self) -> tuple[tuple[float, ...], ...]: ...
```

Also declare `complete_windows(samples: Iterable[TelemetrySampleRecord], window_size: int) -> tuple[InferenceWindow, ...]`. The iterable is expected to be ordered by `(device_id, boot_id, seq)`; the function itself must still split on device/boot boundaries and sequence gaps.

In `detectors.py`, define a frozen `DetectorOutput` with `label: bool`, `score: float`, `model_version: str`, and `mode: Literal["demo", "real"]`; define `Detector` as a Protocol exposing `predict(window: InferenceWindow) -> DetectorOutput`; declare `build_detector(mode: DetectorMode) -> Detector`.

- [ ] **Step 2: Run a compile check for the contracts**

Run: `uv run python -m compileall -q src/digitaltwin/windowing.py src/digitaltwin/detectors.py`
Expected: exit 0; this task adds no behavior.

### Task 2: Implement contiguous, non-overlapping windows under TDD

**Files:**
- Modify: `src/digitaltwin/windowing.py`
- Create: `tests/test_windowing.py`

- [ ] **Step 1: Write boundary tests for complete windows**

Use lightweight `TelemetrySampleRecord` instances with only the relevant ORM attributes populated. Cover: fewer than `window_size` samples yields no window; exactly `window_size` yields one; `2 * window_size + remainder` yields two non-overlapping windows; feature rows use `(accel_x, accel_y, accel_z, gyro_x, gyro_y, gyro_z)`; start/end sequence and event-time bounds come from first/last samples.

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `uv run pytest tests/test_windowing.py -q`
Expected: FAIL because the contract is not implemented.

- [ ] **Step 3: Implement the minimum pure algorithm**

Validate `window_size > 0`; partition ordered samples into runs with identical device/boot and consecutive sequence numbers; split each run into fixed, non-overlapping chunks; ignore only incomplete trailing chunks for inference (do not modify or delete persisted samples).

- [ ] **Step 4: Add tests for boundaries and gaps**

Assert that samples from different devices or boots never share a window, a sequence gap splits runs and starts eligibility again after the gap, no window contains nonconsecutive sequence numbers, and incomplete tails on both sides of a gap are not combined.

- [ ] **Step 5: Run the focused tests**

Run: `uv run pytest tests/test_windowing.py -q`
Expected: PASS.

### Task 3: Implement detector behavior under TDD

**Files:**
- Modify: `src/digitaltwin/detectors.py`
- Create: `tests/test_detectors.py`
- Modify: `tests/test_config.py` only if factory configuration validation requires it.

- [ ] **Step 1: Write tests through the public detector contract**

Assert `build_detector("demo")` returns mode `demo`, stable `model_version="demo-v1"`, and identical outputs for identical feature matrices. Include two windows with clearly distinguishable deterministic outputs according to the selected demo rule; do not use simulator ground-truth labels. Assert `build_detector("real")` raises a clear `ValueError` or project configuration error that names missing model artifact/manifest requirements; it must not return the demo detector.

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `uv run pytest tests/test_detectors.py -q`
Expected: FAIL because detector construction/behavior is not implemented.

- [ ] **Step 3: Implement the demo detector and real-mode failure**

Use one simple deterministic test rule based only on the window feature values, with finite score in `[0.0, 1.0]`, `mode="demo"`, and `model_version="demo-v1"`. Do not describe this rule as a trained model. Reject real mode explicitly with an actionable message explaining that no real artifact/manifest/adapter contract is configured.

- [ ] **Step 4: Run detector and config tests**

Run: `uv run pytest tests/test_detectors.py tests/test_config.py -q`
Expected: PASS; existing settings defaults and validation remain unchanged.

### Task 4: Add inference repository contracts and transaction tests

**Files:**
- Create: `src/digitaltwin/repositories/inference_repository.py`
- Modify: `src/digitaltwin/repositories/__init__.py` if it exports repository classes.
- Create: `tests/test_inference_repository.py`
- Modify: `src/digitaltwin/models/__init__.py` only if model imports need registration (currently it already exports prediction/outbox/sample).

- [ ] **Step 1: Define repository public method signatures**

Implement a repository initialized with `async_sessionmaker[AsyncSession]` and define these public operations before internals:

```python
async def load_samples(self) -> tuple[TelemetrySampleRecord, ...]: ...
async def save_prediction(self, result: InferenceResult, topic: str) -> bool: ...
async def pending_outbox(self, limit: int = 100) -> tuple[OutboxRecord, ...]: ...
async def mark_delivered(self, outbox_id: int) -> None: ...
async def record_publish_failure(self, outbox_id: int, error: str) -> None: ...
```

`save_prediction` returns `False` when window/model identity already exists; a newly inserted prediction and its `OutboxRecord` must be committed in the same transaction. Retain retryable state on publication failure.

- [ ] **Step 2: Write PostgreSQL repository tests**

Use the existing `session_factory` fixture. Test all-sample recovery ordering, atomic prediction plus one serialized inference outbox row, duplicate window/model idempotency, pending-row ordering/limit, delivered timestamp/state after marking, and incremented attempts/error while retaining `pending` after recording failure.

- [ ] **Step 3: Run repository tests and confirm expected initial failures**

Run: `uv run pytest tests/test_inference_repository.py -q`
Expected: FAIL because the repository is not implemented (or fail at the new behavior assertions).

- [ ] **Step 4: Implement minimal transaction-safe repository methods**

Use one `AsyncSession.begin()` transaction for prediction and outbox insertion. Use PostgreSQL `INSERT … ON CONFLICT DO NOTHING … RETURNING` on the existing unique prediction identity; create the outbox only when the prediction insert succeeds. Serialize `InferenceResult` with Pydantic JSON serialization. Select pending rows by ascending outbox ID. On failure, increment attempt count, set last-attempt timestamp/error, and keep state pending. On delivery, set state delivered and delivery/attempt timestamps.

- [ ] **Step 5: Run repository tests**

Run: `uv run pytest tests/test_inference_repository.py -q`
Expected: PASS with the configured PostgreSQL test database.

### Task 5: Add the QoS 1 publisher under TDD

**Files:**
- Create: `src/digitaltwin/publisher.py`
- Create: `tests/test_publisher.py`

- [ ] **Step 1: Define the publisher repository boundary and operation**

In `publisher.py`, define `InferenceRepository` as a Protocol with `mark_delivered(outbox_id: int) -> None` and `record_publish_failure(outbox_id: int, error: str) -> None`. Declare:

```python
async def publish_outbox_record(
    client: aiomqtt.Client,
    repository: InferenceRepository,
    record: OutboxRecord,
) -> None: ...
```

It returns normally only after QoS 1 acknowledgment and delivery-state persistence. Publish failure is recorded and re-raised so draining stops instead of hot-looping the same pending row.

- [ ] **Step 2: Write publish acknowledgment/failure tests**

Use a fake client whose `publish` records arguments and either returns normally or raises `MqttError`. Assert topic/payload are passed unchanged with `qos=1`; normal return calls `mark_delivered`; exception calls `record_publish_failure` and does not mark delivered.

- [ ] **Step 3: Run tests and confirm they fail**

Run: `uv run pytest tests/test_publisher.py -q`
Expected: FAIL because the publisher is not implemented.

- [ ] **Step 4: Implement one-message publication**

Call aiomqtt `publish(topic, payload, qos=1)`. aiomqtt 2.5.1 awaits MQTT publication confirmation when QoS is nonzero, so normal return is the acknowledgment boundary. On exception, record the failure and preserve retryability; do not report success.

- [ ] **Step 5: Run publisher tests**

Run: `uv run pytest tests/test_publisher.py -q`
Expected: PASS.

### Task 6: Implement startup recovery and sample-triggered inference

**Files:**
- Modify: `src/digitaltwin/worker.py`
- Create: `tests/test_worker.py`

- [ ] **Step 1: Refactor worker dependencies behind injectable orchestration seams**

Keep `run(settings)` as the process entry point. Extract small internal functions for processing eligible windows and draining pending outbox rows; accept a fakeable client/repository/detector in test-facing functions rather than constructing those dependencies inside every behavior under test.

- [ ] **Step 2: Write failing worker orchestration tests**

Test that real mode fails before connecting to MQTT; startup loads persisted samples and processes complete eligible windows; incomplete windows wait; new samples are inserted before window processing; duplicate samples do not invoke detector/save prediction; pre-existing predictions are not duplicated; and an outbox failure remains pending for a later drain attempt.

- [ ] **Step 3: Run worker tests and confirm they fail**

Run: `uv run pytest tests/test_worker.py -q`
Expected: FAIL on missing recovery/orchestration behavior.

- [ ] **Step 4: Implement startup recovery and per-message processing**

At startup, build the configured demo detector and load ordered persisted samples, form complete windows, and save predictions only where the repository’s unique identity allows. For each validated incoming message, insert first; only a newly inserted sample triggers a fresh sample reload/window processing. Duplicate messages do not rerun detector inference. Keep MQTT and DB errors observable and let the existing reconnect loop recover MQTT connectivity.

- [ ] **Step 5: Drain the outbox on startup and after processing samples**

Publish pending rows until the query returns none or a publish error interrupts the current connection. A failed row stays pending; reconnect/startup drains it again. Avoid busy loops on a failed publish.

- [ ] **Step 6: Run focused worker tests**

Run: `uv run pytest tests/test_worker.py tests/test_ingest.py -q`
Expected: PASS.

### Task 7: Wire Phase 4 runtime configuration and documentation

**Files:**
- Modify: `compose.yaml`
- Modify: `data_flow.md`
- Modify: `state_machines.md`
- Modify: `docs/superpowers/plans/2026-11-23-fall-detection-mvp.md`

- [ ] **Step 1: Update Compose comments/config**

Remove the obsolete Phase 3-only worker comment and ensure worker `DIGITALTWIN_MODEL_MODE`, `DIGITALTWIN_WINDOW_SIZE`, and `DIGITALTWIN_SAMPLE_RATE_HZ` match existing settings and simulator defaults. Do not add credentials or model paths that are not required for demo mode.

- [ ] **Step 2: Update project context flows and states**

Document verified telemetry → persisted sample → window → prediction/outbox movement in `data_flow.md`. Document pending → delivered and retry behavior in `state_machines.md`; retain the note that `failed` is not transitioned to. Keep glossary terms unchanged unless implementation adds a genuinely new domain concept.

- [ ] **Step 3: Mark roadmap Phase 4 verified only after evidence is available**

Replace the unchecked Phase 4 status and add concise file/evidence bullets only after all relevant tests and runtime verification pass. If broker/database integration is unavailable, state that exact verification limit rather than claiming it passed.

- [ ] **Step 4: Review documentation against implementation**

Run: `git diff --check`
Expected: exit 0, no whitespace errors; every claim in docs is backed by code/test evidence.

### Task 8: Full verification and Phase 4 acceptance

**Files:**
- No new source files; fix only Phase 4 regressions discovered by the checks.

- [ ] **Step 1: Run all tests**

Run: `uv run pytest -q`
Expected: PASS. If PostgreSQL is unavailable, report the connection failure explicitly and run the pure unit subset separately; do not describe the full suite as passing.

- [ ] **Step 2: Run Ruff**

Run: `uv run ruff check .`
Expected: exit 0.

- [ ] **Step 3: Run compile check**

Run: `uv run python -m compileall -q src/digitaltwin`
Expected: exit 0.

- [ ] **Step 4: Verify database migrations remain compatible**

Run: `uv run alembic upgrade head`
Expected: exit 0 and no new migration required when existing prediction/outbox schema suffices. If a schema change was required, verify both fresh upgrade and downgrade/upgrade on a disposable DB.

- [ ] **Step 5: Verify live broker-to-database-to-inference path when services are available**

Start Compose and run the finite simulator with at least two configured windows. Verify unique samples, one prediction and outbox row per eligible window/model identity, correct inference topic/payload/mode, and delivered outbox state after MQTT QoS 1 acknowledgment. Restart the worker with a pending outbox row and confirm retry delivery without duplicate prediction. If unavailable, leave the Phase 4 runtime verification visibly marked as not run.

- [ ] **Step 6: Confirm working tree evidence and report**

Run: `git status --short` and `git diff --check`.
Expected: only Phase 4 source, tests, Compose, project context, and roadmap changes are present; report exact test/lint/integration outcomes and any real-model limitation.
