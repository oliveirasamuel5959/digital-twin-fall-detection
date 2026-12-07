# Fall-Detection Digital Twin

This context captures the domain language for the telemetry-to-prediction fall-detection MVP.

## Language

**Device**:
An identity that emits canonical motion telemetry: the simulator, an iPhone running Phyphox (via the HTTP producer, which publishes as the phone's device ID), or a physical ESP32 (deferred).
_Avoid_: Client
<!-- source: spec/00-product-and-domain.md:25 -->

**Wearer**:
The person who wears a device and whose motion the digital twin mirrors. A wearer's activity estimate and fall alerts are about the wearer; the device is only how they are observed.
_Avoid_: User, patient, subject
<!-- source: grilling session 2026-12-05 (FIWARE context model) -->

**Wear position**:
Where on the body a real device is worn while capturing telemetry. The LSTM detector's recordings and live use assume the phone is worn at the waist; telemetry captured in another wear position is not comparable.
_Avoid_: Placement, mount
<!-- source: grilling session 2026-12-05 -->

**Boot**:
One device runtime session, identified by a boot ID; sequence numbers are monotonic within it.
_Avoid_: Session, run
<!-- source: spec/00-product-and-domain.md:26 -->

**Recording session**:
A persisted simulated or real collection interval with a source and lifecycle status. Telemetry and derived records belong to one recording session; simulated sessions include a scenario ID.
_Avoid_: Boot, MQTT session
<!-- source: src/fall_detection/schemas/session.py -->

**Telemetry sample**:
One timestamped six-axis observation: acceleration xyz and angular velocity xyz in SI units.
_Avoid_: Reading, event
<!-- source: spec/00-product-and-domain.md:27 -->

**Sample sequence**:
The monotonic sequence number within a device boot, used to identify duplicates and gaps. A gap means samples are missing — from loss in transit or because the device was unreachable for too long — and no inference window spans it.
_Avoid_: Sample index
<!-- source: spec/00-product-and-domain.md:28 -->

**Inference window**:
A fixed-size ordered set of telemetry samples for one device and boot, with no sequence gaps. Consecutive windows start one window stride apart, so they overlap when the stride is smaller than the window size.
_Avoid_: Batch, frame
<!-- source: spec/00-product-and-domain.md:29; docs/adr/0001-live-lstm-inference-parity.md -->

**Window stride**:
The number of samples between the starts of two consecutive inference windows in one gap-free run; each detector defines its own window size and stride.
_Avoid_: Step, hop
<!-- source: docs/adr/0001-live-lstm-inference-parity.md -->

**Prediction**:
Binary fall/no-fall model output for one inference window; it is not confirmation of a real-world fall.
_Avoid_: Confirmed fall, ground truth
<!-- source: spec/00-product-and-domain.md:30 -->

**Ground-truth label**:
Simulator/replay evaluation metadata that is never included as a production telemetry claim or substituted for model output.
_Avoid_: Prediction label
<!-- source: spec/00-product-and-domain.md:31 -->

**Demo detector**:
A deterministic test double for exercising the data path; its outputs are identified as demo/test-only.
_Avoid_: LSTM model, trained detector
<!-- source: spec/00-product-and-domain.md:32 -->

**LSTM detector**:
The trained fall model that scores each inference window with a probability of a fall; its predictions are real model output but still not confirmed falls.
_Avoid_: Demo detector, ground truth
<!-- source: docs/adr/0001-live-lstm-inference-parity.md -->

**Outbox record**:
A durable pending MQTT publication associated with a committed prediction, allowing delivery retries.
_Avoid_: Queue item
<!-- source: spec/00-product-and-domain.md:33 -->

**Activity estimate**:
A coarse still/walking/running reading of how much the wearer is moving, taken from recent telemetry samples. It is not a model output and never stands in for, or is mixed with, a prediction.
_Avoid_: Activity prediction, activity classification
<!-- source: docs/adr/0002-avatar-activity-heuristic.md -->

**Fall alert**:
A notice opened by a prediction that flags a fall. It stays open, collecting any further fall predictions, until a person acknowledges it. Like the prediction behind it, it is not a confirmed fall.
_Avoid_: Fall event, confirmed fall, alarm
<!-- source: spec/07-digital-twin-avatar.md -->

**Hop latency**:
The delay across one link of the pipeline, such as a sample's insertion after it was sensed or a prediction's delivery to the broker after it was saved.
_Avoid_: Lag
<!-- source: spec/09-metrics-and-evaluation.md -->

**Pipeline latency**:
The time from the moment the last sample of an inference window was sensed to the moment that window's prediction reaches a twin client: the delay "from the fact to the screen". A property of the system, not of the model.
_Avoid_: End-to-end latency (ambiguous), delay
<!-- source: spec/09-metrics-and-evaluation.md -->

**Detection latency**:
The time from the real onset of a fall to the opening of its fall alert. It includes waiting for an inference window to contain the fall, so it is dominated by window length and stride, not by the network.
_Avoid_: Response time, end-to-end latency
<!-- source: spec/09-metrics-and-evaluation.md -->

**Inference time**:
The wall time a detector takes to score one inference window.
_Avoid_: Model latency
<!-- source: spec/09-metrics-and-evaluation.md -->

**Avatar**:
The twin's visual body for one device. While no fall alert is open its posture follows the activity estimate; while one is open it lies fallen. It is offline when the device stops sending telemetry.
_Avoid_: Character, model (overloaded with the LSTM)
<!-- source: spec/07-digital-twin-avatar.md -->
