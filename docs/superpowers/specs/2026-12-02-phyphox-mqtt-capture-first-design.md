# Phyphox MQTT Capture-First Design

**Status:** Approved direction; capture-first stage only. The bridge parser and live ingestion are explicitly gated on inspecting a real payload from the user's iPhone.

## Context

The project currently has a deterministic simulator and canonical telemetry worker, but no iPhone sensor source. Phyphox's iOS app can publish MQTT JSON periodically, yet the exact experiment payload, timing fields, source sequence behavior, and measured cadence have not been captured on the target phone. Implementing a parser now would require guessing those fields and could produce fabricated or misleading event timestamps.

The first increment will configure a safe local path to capture a short real Phyphox MQTT message. Once the user supplies a redacted sample, the payload's actual shape and timing semantics can inform the bridge design. This increment does not implement a parser or change worker behavior.

## Approved approach

Use Phyphox's built-in MQTT JSON output to publish to a dedicated raw source topic on the local Mosquitto broker. Use a distinct subscriber identity with read-only access to that raw topic to inspect messages. Both devices must be on the user's trusted private LAN. Credentials and device identifiers are placeholders in tracked files; real credentials remain local and uncommitted.

Raw topic for the first capture:

```text
fall/v1/sources/phyphox/phyphox-iphone-01/batches
```

The phone account may publish only to that topic. The capture account may subscribe only to that topic. Neither identity can read or write canonical telemetry, inference results, or another device's topics. The existing worker and simulator identities keep their current permissions.

README instructions will explain how to:

1. Set local Phyphox phone and capture-subscriber credentials in `.env`.
2. Regenerate the local Mosquitto password file and restart the broker as required.
3. Find the computer's LAN IP and configure a Phyphox MQTT JSON network connection to that address and the raw topic, using QoS 1/persistence where the app exposes it.
4. Start a bounded subscriber on the computer, begin a short foreground phone experiment, save one or a few raw payloads locally, and redact credentials and personal information before sharing a sample for parser design.
5. Stop the subscriber and explain that no database rows or predictions are expected at this stage because there is no bridge yet.

Do not invent a Phyphox `.phyphox` experiment file or claim that its payload has the required fields. The README must say to inspect the installed app's available buffers and export/connection configuration; implementation of the bridge is gated until a sample confirms UTC capture-start, per-sample elapsed time, sequence or a verifiable time grid, six channels, units, and batch behavior.

## Included changes

- Create a root `README.md` with project overview and the capture-only setup/runbook described above.
- Extend the development Mosquitto ACL and password-generation script with dedicated Phyphox phone-publisher and capture-subscriber identities, least-privilege topic scopes, and placeholder environment variables.
- Add focused checks for the new configuration/ACL behavior where practical without creating a runtime parser or publishing real data during automated tests.
- Preserve the already-approved Phase 6/7 specification changes and leave the existing worker, simulator contract, canonical telemetry schema, database schema, and dashboard unchanged.

## Explicitly out of scope for this increment

- Parsing raw Phyphox batches, assigning canonical boot/sequence values, or publishing canonical telemetry.
- Changing the worker or `TelemetrySample` schema.
- Modifying database tables or storing the capture payload in PostgreSQL.
- TLS listener/certificate provisioning. The first capture uses the already-approved plaintext MQTT listener only on a trusted LAN; no real-person data or untrusted network is in scope.
- Resampling, timestamp fallback, or acceptance of payloads without verified per-sample time.

## Verification and handoff gate

- Compose configuration remains valid after adding the capture identities/config.
- ACL review confirms the phone identity can only write the one raw topic, the capture identity can only read that raw topic, and existing worker/device ACLs are unchanged.
- The password generator contains placeholder-driven entries and does not commit the generated password file.
- Automated tests/checks pass without requiring an iPhone or live broker.
- The README's documented subscriber command connects with the capture identity, and manual user verification confirms a real phone message arrives on the expected raw topic. This device-dependent step is reported as pending until the user runs it.
- After the user shares a sanitized payload sample, verify actual field names, timestamps, sequence/time-grid semantics, units, axis orientation, rate, batch size, and reconnect behavior. Only then specify and implement the bridge parser and canonical publisher.
