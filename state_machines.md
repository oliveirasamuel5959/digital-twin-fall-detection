# State Machines — Fall-Detection Digital Twin

> Entity lifecycles. What states exist, how transitions happen, what guards them.

## Outbox message

**States:** pending, delivered, failed
**Initial:** pending
**Transitions:**
- pending → delivered after the MQTT broker acknowledges publication.
- Publish failure records the attempt and error while leaving the message pending and retryable.
- No transition to failed is performed by current behavior.
**Source:** `src/digitaltwin/models/outbox.py:20-24`, `src/digitaltwin/models/outbox.py:37-49`, `src/digitaltwin/repositories/inference_repository.py`, `src/digitaltwin/publisher.py`.

## Inference window

**States:** no persisted lifecycle states
**Eligibility:** a window is eligible when it is complete, contiguous, belongs to one device and boot, and has no recorded prediction for the selected model identity. Incomplete/gapped windows are not inferred; after a gap, a new contiguous run may form a window.
**Source:** `src/digitaltwin/windowing.py`, `src/digitaltwin/worker.py`, `spec/03-windowing-and-inference.md:6-11`.
