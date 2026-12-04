# Phyphox on iOS for Live Sensor Ingestion

**Research date:** 2026-12-01  
**Scope:** Official Phyphox iOS support for forwarding iPhone acceleration (including gravity) and gyroscope measurements into this project's local telemetry pipeline. This note distinguishes documented product capabilities from the deployment design still needing validation.

## Decision summary

The iPhone can replace the planned ESP32/MPU6050 as a live sensor source for development and demonstrations. The most direct path is Phyphox's experiment-level MQTT connection: configure the experiment to publish JSON to a broker reachable from the phone, then subscribe to that topic in the Python ingestion path. The current Phyphox iOS source contains an MQTT client and publisher implementations, while the official file-format documentation describes periodic MQTT publishing.

This is periodic network publishing, not a continuous WebSocket/SSE stream. The remote-access HTTP interface is a second option: a local consumer can poll the phone's `/get` endpoint. Official docs describe HTTP request/response behavior and do not document server-push streaming.

Do not treat this as hardware-phase acceptance yet. Verify a real iPhone's selected experiment, axis mapping, units, effective sample rate, network permissions, and foreground/background behavior before claiming parity with the ESP32 publisher.

## Evidence from official sources

### MQTT publishing from an experiment

Phyphox's [Network Connections file-format documentation](https://phyphox.org/docs/file-format/network-connections/) describes `mqtt/csv`, `mqtt/json`, `mqtts/csv`, and `mqtts/json` connection services. A positive `interval` sets periodic trigger timing in seconds. The JSON service groups configured send elements into one JSON object and publishes it to `sendTopic`. MQTT QoS 0 is the default; setting JSON persistence enables QoS 1. The documentation explicitly says there is no offline message queue, so messages generated while disconnected are not sent later.

The official [Phyphox iOS source repository](https://github.com/phyphox/phyphox-ios) contains an MQTT client implementation at [`MqttClient.swift`](https://raw.githubusercontent.com/phyphox/phyphox-ios/master/phyphox-iOS/phyphox/Experiments/NetworkConnection/MqttClient.swift). It implements MQTT 3.1.1 over plain TCP or TLS and supports publishing at QoS 0 or 1, subscription to one topic, optional username/password authentication, keep-alive and reconnect attempts. QoS 2 is not implemented. The source also has experiment network-connection handlers for MQTT CSV/JSON variants. The official format docs do not explicitly state iOS support, so the iOS source is the evidence for that platform support.

**Practical implication:** the phone needs to reach a broker (for example, Mosquitto) on the LAN. Phyphox publishes to the broker; the Python service consumes from it. It is not a direct publisher to an arbitrary Python process unless that process also exposes a compatible MQTT broker.

### HTTP remote access is pull-based

The official [Remote control guide](https://phyphox.org/remote-control/) says to enable remote access from an experiment, then use a browser on the same network to control the experiment and download its data. It recommends a trusted, password-protected hotspot when appropriate. The [Remote-interface documentation](https://phyphox.org/docs/remote-interface/) describes `/get` as returning measured buffer data and current status in a JSON response, and `/export` as generating an export. It notes that iOS runs the server on port 80 by default, while the port can be changed in settings. The API documentation describes request/response endpoints; it does not document WebSocket, SSE, or another server-push stream.

**Practical implication:** a Python client could poll `/get`, but MQTT is the closer match to the repository's existing broker ingestion path.

### Sensor meaning and units

The official [experiment input documentation](https://phyphox.org/docs/file-format/input/) lists `accelerometer` and `gyroscope` inputs. It documents accelerometer output in m/s², including Earth's acceleration while the device is at rest, and gyroscope output in rad/s. Sensor rate is configured in Hz; zero means “as fast as possible,” and the achievable rate depends on the device. The documentation explains rate strategies but does not state a guaranteed iPhone sampling rate.

Apple's [Core Motion documentation](https://developer.apple.com/documentation/coremotion/cmmotionmanager) independently distinguishes raw accelerometer readings in G (including gravity) from gyroscope rotation rates in radians per second. Phyphox's documented accelerometer values are already in m/s², matching this project's current wire contract; if consuming Core Motion directly instead of Phyphox, acceleration conversion and axis mapping would be necessary.

### Export is available as a fallback

Phyphox's [export formats page](https://phyphox.org/export-formats/) lists CSV, tab-separated values, and Excel. This is a useful offline/replay fallback but does not satisfy the user's selected live-stream behavior by itself.

## Recommended integration shape

1. Configure a Phyphox experiment with accelerometer and gyroscope inputs, including gravity in acceleration.
2. Add an MQTT JSON network connection with an interval and a dedicated topic, targeting a broker address reachable from the iPhone. Use TLS if the local broker and app experiment configuration support the desired setup; otherwise keep it confined to a trusted local network.
3. Have the project ingest adapter map the JSON buffers to `TelemetrySample`, assign a stable `device_id`, a generated boot/session identifier, and monotonically increasing sequence numbers, and create UTC event timestamps. Preserve sample ordering; reject or explicitly account for missing timestamps/rate changes rather than fabricating a sensor time.
4. Reuse existing validation, persistence, windowing, prediction, and Grafana paths after the adapter produces the shared telemetry contract.
5. Keep the synthetic simulator available for deterministic automated acceptance. Phone capture is a real sensor source, not a replacement for deterministic regression fixtures.

This is a candidate design, not an implemented contract. Before implementation, agree on the exact Phyphox experiment/buffer schema and time semantics. In particular, the official MQTT docs say that the interval controls connection execution, but do not by themselves establish the sensor sample rate or a reliable timestamp for each sample batch.

## Validation still required on the actual iPhone

- Can the chosen stock/custom experiment publish to the LAN broker while recording?
- What is the effective accelerometer and gyroscope sampling cadence, and can it meet the configured inference window expectations?
- What are the experiment's JSON field names, value cardinality, and timestamp semantics?
- Does iOS local-network permission need to be granted for the chosen broker path?
- Does publishing continue with the screen locked or the app backgrounded? Treat foreground operation as the supported MVP until tested.
- Does the chosen experiment's coordinate orientation match the application's intended axis convention for phone placement?
- Is a clock-derived timestamp sufficient, or must an experiment buffer include sample timestamps for correct event times?

## Project impact

If this direction is adopted, replace the ESP32-specific Phase 6 requirements in `spec/05-esp32-firmware.md` with a Phyphox/iPhone publisher or ingestion-adapter phase. Update `spec/06-end-to-end-verification.md` and the domain data-flow documentation to say that the device/source may be an iPhone rather than only an ESP32 or simulator. Keep hardware-specific claims about sampling, axis orientation and timing explicitly unverified until the phone test is performed.

## Sources

- [Phyphox Network Connections](https://phyphox.org/docs/file-format/network-connections/) — MQTT services, interval, JSON payload behavior, QoS/persistence, no offline queue.
- [Phyphox iOS source: MqttClient.swift](https://raw.githubusercontent.com/phyphox/phyphox-ios/master/phyphox-iOS/phyphox/Experiments/NetworkConnection/MqttClient.swift) — iOS MQTT 3.1.1 client capabilities.
- [Phyphox Remote control](https://phyphox.org/remote-control/) — enablement, same-network browser control and download workflow.
- [Phyphox Remote interface](https://phyphox.org/docs/remote-interface/) — `/get`, `/export`, JSON request/response behavior, iOS server port note.
- [Phyphox Experiment input format](https://phyphox.org/docs/file-format/input/) — sensor types, units, and rate configuration.
- [Phyphox Export formats](https://phyphox.org/export-formats/) — CSV, TSV and XLS fallback.
- [Apple Core Motion CMMotionManager](https://developer.apple.com/documentation/coremotion/cmmotionmanager) — iOS raw accelerometer and gyroscope APIs and native units.
- [Phyphox iOS source repository](https://github.com/phyphox/phyphox-ios) — first-party platform implementation.
