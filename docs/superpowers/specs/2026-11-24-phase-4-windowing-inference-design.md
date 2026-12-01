# Phase 4 — Windowing and Inference Design

**Date:** 2026-11-24
**Status:** Approved; implementation planning complete.

## Goal and boundary

Implement the Phase 4 path from persisted telemetry samples to durable, published inference results. Preserve the project's locked behavior: samples are persisted before inference; windows are fixed-size, contiguous, non-overlapping, and isolated by device and boot; prediction and outbox commit atomically; MQTT publication uses QoS 1 and retries after failures.

The demo detector is deterministic and explicitly test-only. No trained model, model artifact, manifest, preprocessing contract, or labeled evaluation dataset is present. Therefore this phase must not invent an artifact format or claim trained-model inference. Real mode will fail clearly unless the existing implementation has complete, explicitly supplied inputs; no fallback to demo is permitted. The actual real-model adapter contract remains blocked on those model details.

## Architecture and data flow

1. The worker validates each MQTT telemetry topic/payload and inserts the sample idempotently.
2. Once persisted, the sample can participate in an ordered stream keyed by `(device_id, boot_id)`.
3. A window assembler yields only complete, fixed-size, non-overlapping runs whose sequence numbers are consecutive. A gap resets continuity; it does not discard persisted samples or bridge the gap.
4. A detector interface consumes the six features in the established order: acceleration xyz, then angular velocity xyz. The deterministic demo implementation returns stable output labeled `demo` and a test-only model identity.
5. For an eligible window with no existing prediction for its window/model identity, one transaction inserts the prediction and its serialized inference outbox message.
6. An outbox publisher sends pending messages to the device inference topic at QoS 1. It marks a row delivered only after the publish acknowledgment; transient failures leave it pending for retry.
7. At worker startup, persisted samples are scanned/reconstructed so complete contiguous windows not yet predicted are processed. Partial windows remain persisted and await further samples.

Prediction identity continues to use the existing unique constraint over device, boot, window start/end sequence, and model version. Inference payloads remain `InferenceResult` and make no ground-truth claim.

## Components

- **Windowing module:** pure contiguous window formation from ordered telemetry records; explicit size; no DB or MQTT dependency.
- **Detector boundary:** small interface plus deterministic demo implementation. Real mode performs clear fail-fast validation for absent/incomplete real-model inputs and never silently uses demo.
- **Inference repository:** transactional persistence for prediction plus outbox, and lookup/list methods required for recovery and pending publication.
- **Outbox publisher:** publishes one pending message at QoS 1 and records acknowledgment or leaves retryable state on failure.
- **Worker orchestration:** persist-before-infer, startup recovery, per-message processing, outbox draining, and reconnect behavior.
- **Configuration and Compose:** use existing `model_mode`, `window_size`, and `sample_rate_hz`; wire the Phase 4 worker settings while preserving current service boundaries.

No new dependency or model runtime is introduced for demo mode.

## Failure and recovery behavior

- Invalid telemetry is rejected and not persisted or inferred.
- Duplicate telemetry remains idempotent and does not trigger duplicate inference.
- Sequence gaps, boot changes, and device changes cannot be joined into a window.
- Database failure prevents inference; prediction/outbox partial commit is impossible because they share one transaction.
- Existing prediction identity prevents duplicate predictions during recovery or concurrent redelivery.
- Publish failure or missing acknowledgment leaves the outbox pending and retryable. QoS 1 may cause duplicate delivery after acknowledgment ambiguity; stable prediction identity allows consumers to deduplicate.
- Real mode without sufficient model inputs fails at startup with an actionable configuration error. It does not run the demo detector.

## Verification

Unit tests cover window size/order/non-overlap, incomplete windows, gaps, device and boot isolation, deterministic demo outputs, and real-mode fail-fast behavior. Repository tests cover atomic prediction/outbox writes, unique window identity, pending-row selection, and delivery state changes. Worker/publisher tests exercise persisted-sample recovery, duplicate handling, publish retry, and acknowledgment semantics. Run the full pytest suite and Ruff. Where Docker/PostgreSQL/Mosquitto are available, verify a finite simulator run produces expected persisted windows/predictions/outbox rows and published inference messages, including restart recovery.

## Explicitly out of scope

- Choosing or implementing a real model framework, artifact serialization format, preprocessing/scaler contract, manifest schema, or score threshold without the missing model inputs.
- Model accuracy claims or evaluation against simulator ground truth.
- Grafana provisioning (Phase 5), ESP32 firmware (Phase 6), or the full integrated acceptance phase (Phase 7).
- Automated retention/deletion of telemetry, predictions, or outbox history.
