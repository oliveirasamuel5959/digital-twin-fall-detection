# Phyphox Capture-First Setup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable the user to capture and inspect a few raw Phyphox iOS MQTT JSON messages on the local broker, before designing or implementing the parser/bridge.

**Architecture:** Configure two least-privilege Mosquitto identities for one raw source topic: the phone may publish only, and the capture subscriber may read only. Document Phyphox setup and a bounded subscriber command in a new root README. Keep captured payloads as local scratch data. Do not add a parser, bridge service, database ingestion, or worker changes.

**Tech Stack:** Docker Compose (`docker-compose.yaml`), Mosquitto 2 ACL/password file, Bash, pytest, Phyphox iOS MQTT JSON.

---

## Assumptions and grounded contracts

- There is no tracked root `README.md`; `spec/README.md` is the numbered normative spec index. The feature adds a new root `README.md` for developer setup and the Phyphox capture runbook.
- The current broker exposes plaintext MQTT on the LAN at `${MQTT_PORT:-1883}` and disallows anonymous clients. The user authorized this first capture only on a trusted private LAN. README must warn that credentials and motion data are visible to network participants; no untrusted network or real-person study data is in scope.
- The single capture topic is `fall/v1/sources/phyphox/phyphox-iphone-01/batches`. The fixed phone username is `phyphox-iphone-01`; the capture-only subscriber username is `phyphox-capture`.
- New environment variables are `PHYPHOX_MQTT_USERNAME`, `PHYPHOX_MQTT_PASSWORD`, `PHYPHOX_CAPTURE_USERNAME`, and `PHYPHOX_CAPTURE_PASSWORD`. Tracked defaults are explicitly placeholders. Real credentials belong in ignored `.env`; generated `docker/mosquitto/passwd` remains ignored.
- ACL grants are exact-topic only. Phone can publish to its raw topic but cannot subscribe. Capture identity can subscribe to that raw topic but cannot publish. Neither may access canonical telemetry, inference, or other device topics. Existing worker/demo ACL behavior stays unchanged.
- Phyphox supports periodic MQTT JSON publishing, but the exact iOS payload fields, timing fields, units as selected in-app, sample indices, and achieved rate have not been captured. README must not invent an experiment file or promise those fields exist.
- User will capture a small sample, remove credentials and personal information, and share it. The bridge/parser and all canonical telemetry/database behavior are explicitly deferred until the actual message is inspected.
- The current spec Phase 6/7 rewrite and research note are already uncommitted in the checkout. Preserve those existing changes; this implementation plan adds only the capture-first setup, tests, and root README. Do not commit unless separately asked.

## File map

- Modify `docker/mosquitto/acl.conf`: add the fixed phone publisher and capture subscriber with exact raw-topic permissions.
- Modify `scripts/gen-mosquitto-auth.sh`: generate entries for both new identities without printing passwords.
- Modify `.env.example`: add the four placeholder credential variables and trusted-LAN note.
- Create `tests/test_phyphox_acl.py`: assert the exact ACL permissions and ensure neither new identity has a broader grant.
- Create `README.md`: document setup, broker host discovery, Phyphox MQTT configuration, bounded capture, redaction, trust boundary, and the no-bridge limitation.

## Task 1: Lock the least-privilege ACL contract

**Files:**
- Create: `tests/test_phyphox_acl.py`
- Modify: `docker/mosquitto/acl.conf`

- [ ] **Step 1: Write a focused ACL parser test**

Write a small test-only `acl_for(username: str) -> set[tuple[str, str]]` that reads `docker/mosquitto/acl.conf`, identifies each `user NAME` block, and collects its `topic read|write TOPIC` lines until the next user block. Test exact permissions:

```python
def test_phone_can_only_publish_raw_phyphox_batches():
    assert acl_for("phyphox-iphone-01") == {
        ("write", "fall/v1/sources/phyphox/phyphox-iphone-01/batches")
    }


def test_capture_identity_can_only_read_raw_phyphox_batches():
    assert acl_for("phyphox-capture") == {
        ("read", "fall/v1/sources/phyphox/phyphox-iphone-01/batches")
    }
```

Also assert both ACL blocks are present only once and neither grants a wildcard, canonical telemetry, or inference permission. Keep the existing worker/demo rules and assert their expected permissions remain unchanged.

- [ ] **Step 2: Run the focused test and confirm the intended failure**

Run: `uv run pytest tests/test_phyphox_acl.py -q`
Expected: FAIL because the Phyphox ACL blocks do not exist yet, not because of a parser/test error.

- [ ] **Step 3: Add exact ACL blocks**

Append to `docker/mosquitto/acl.conf`:

```conf
# Phyphox iPhone: may publish only its raw capture batch.
user phyphox-iphone-01
topic write fall/v1/sources/phyphox/phyphox-iphone-01/batches

# Capture subscriber: may inspect only that raw batch topic.
user phyphox-capture
topic read fall/v1/sources/phyphox/phyphox-iphone-01/batches
```

- [ ] **Step 4: Run ACL tests and inspect the diff**

Run: `uv run pytest tests/test_phyphox_acl.py -q`
Expected: all assertions pass, including unchanged worker/demo permissions.

## Task 2: Add local placeholder credentials and password generation

**Files:**
- Modify: `.env.example`
- Modify: `scripts/gen-mosquitto-auth.sh`

- [ ] **Step 1: Add placeholder-only environment variables**

Add this section under the existing Mosquitto variables in `.env.example`:

```dotenv
# Phyphox capture-only test (trusted private LAN only; bridge not implemented).
PHYPHOX_MQTT_USERNAME=phyphox-iphone-01
PHYPHOX_MQTT_PASSWORD=replace-with-a-local-phyphox-password
PHYPHOX_CAPTURE_USERNAME=phyphox-capture
PHYPHOX_CAPTURE_PASSWORD=replace-with-a-local-capture-password
```

Add a comment to replace both placeholder passwords in ignored `.env`; never add real credentials.

- [ ] **Step 2: Extend the password generator minimally**

Read `.env` as the script currently does, define the four Phyphox values with the same development fallbacks, and append two `mosquitto_passwd -b /work/passwd USER PASS` operations after the existing worker and simulator entries. Preserve the existing `docker/mosquitto/passwd` output path, ownership/mode, and no-secret-print behavior. Update the final status message to list usernames only.

- [ ] **Step 3: Verify shell syntax and environment names**

Run:

```bash
bash -n scripts/gen-mosquitto-auth.sh
python -c 'from pathlib import Path; text=Path(".env.example").read_text(); names=("PHYPHOX_MQTT_USERNAME", "PHYPHOX_MQTT_PASSWORD", "PHYPHOX_CAPTURE_USERNAME", "PHYPHOX_CAPTURE_PASSWORD"); assert all(name in text for name in names); print("Phyphox placeholder variables present")'
```

Expected: shell syntax exits 0 and prints `Phyphox placeholder variables present`.

## Task 3: Write the capture-only root README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Document scope and prerequisites**

Explain that the simulator/worker/database/Grafana path exists, but no Phyphox parser or bridge exists yet; raw capture will not create database rows, predictions, or Grafana series. List Docker Compose, a Phyphox iOS phone, and a trusted private LAN shared with the host.

- [ ] **Step 2: Document broker setup and host address**

Provide the literal local setup commands:

```bash
cp .env.example .env
```

Then instruct the user to edit the two `PHYPHOX_*_PASSWORD` values in `.env`, regenerate `docker/mosquitto/passwd` with `scripts/gen-mosquitto-auth.sh`, and start Mosquitto with `docker compose up -d mosquitto`. Explain to use the host computer's LAN IPv4 address in Phyphox, not `localhost`, `127.0.0.1`, or the container service name. Avoid showing secret values in README commands/output.

- [ ] **Step 3: Document Phyphox connection without inventing fields**

Tell the user to use an experiment with accelerometer including gravity and gyroscope, add a network connection of type MQTT JSON, point it to `<host-lan-ip>:1883`, set the raw topic `fall/v1/sources/phyphox/phyphox-iphone-01/batches`, and use the phone credential values from `.env`. Explain that Phyphox JSON persistence enables QoS 1 if that control is exposed in the selected experiment. Tell the user to inspect available send buffers and their names in the installed app; do not promise a timestamp, sample index, UTC anchor, unit field, or a specific `.phyphox` template.

- [ ] **Step 4: Add a bounded capture-subscriber command**

Document that the phone and computer must be on the same trusted Wi-Fi, that the subscriber starts before the experiment, and that the command exits after three messages. Use this exact command after exporting the `.env` values into the shell:

```bash
set -a
. ./.env
set +a

docker compose exec -T \
  -e CAPTURE_USER="$PHYPHOX_CAPTURE_USERNAME" \
  -e CAPTURE_PASS="$PHYPHOX_CAPTURE_PASSWORD" \
  mosquitto sh -c 'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$CAPTURE_USER" -P "$CAPTURE_PASS" -t fall/v1/sources/phyphox/phyphox-iphone-01/batches -v -C 3'
```

Explain that the command subscribes from inside the Mosquitto container to its private listener; `-C 3` stops after three publications. For slower periodic publishing, the user may stop it with Ctrl-C after seeing enough output.

- [ ] **Step 5: Document safe payload handoff and limitations**

Ask the user to share only a small redacted payload sample with credentials, device/person identifiers, and sensitive raw motion data removed; preserve field names/types and array lengths when feasible. Warn that Phyphox MQTT has no offline queue, the broker listener is plaintext and intended only for a trusted private LAN, and captures should remain local. State that implementation begins only after the actual payload's UTC anchor, elapsed times, sequence/time-grid semantics, axis/unit meanings, and batch behavior are understood.

## Task 4: Validate Compose and run focused/full checks

**Files:**
- Verify only: current capture setup files.

- [ ] **Step 1: Validate Compose and ACL contract**

Run:

```bash
docker compose config --quiet
uv run pytest tests/test_phyphox_acl.py -q
```

Expected: Compose resolves and focused ACL tests pass.

- [ ] **Step 2: Run complete checks**

Run:

```bash
uv run pytest
uv run ruff check .
bash -n scripts/gen-mosquitto-auth.sh
git diff --check
```

Expected: the full suite passes, Ruff reports no findings, Bash syntax is valid, and no whitespace errors are reported.

- [ ] **Step 3: Review generated credential handling**

If running `scripts/gen-mosquitto-auth.sh`, first check whether `docker/mosquitto/passwd` exists and ensure `.env` contains local placeholder replacements; do not overwrite a populated password file without user consent. Verify the generated file remains ignored and is not included in version control. Test positive phone publish/capture receive and negative canonical/inference permissions only when local credentials and broker are available; report those as pending if they cannot safely run without altering the user's environment.

## Acceptance coverage

- [ ] The user has a root README that describes a real Phyphox iOS capture without inventing payload fields or an experiment file.
- [ ] The phone can publish only to `fall/v1/sources/phyphox/phyphox-iphone-01/batches`.
- [ ] The capture user can read only that raw topic and cannot publish.
- [ ] Existing worker and demo-device ACL rules remain unchanged.
- [ ] No bridge/parser, database ingestion, schema, worker, simulator, or dashboard behavior was added or changed.
- [ ] Automated checks pass without requiring an iPhone; live capture remains pending for the user.
