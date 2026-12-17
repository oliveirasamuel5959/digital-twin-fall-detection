#!/usr/bin/env bash
# Generate the Mosquitto password file from .env (dev-only credentials).
# Runs mosquitto_passwd inside the eclipse-mosquitto image so no host install
# is required. The output docker/mosquitto/passwd is gitignored.
set -euo pipefail

cd "$(dirname "$0")/.."

# Load .env if present (compose does the same for variable substitution).
if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

WORKER_USER="${WORKER_MQTT_USERNAME:-worker}"
WORKER_PASS="${WORKER_MQTT_PASSWORD:-worker-dev-password}"
DEV_USER="${SIMULATOR_MQTT_USERNAME:-demo-esp32-01}"
DEV_PASS="${SIMULATOR_MQTT_PASSWORD:-demo-device-password}"
PHYPHOX_USER="${PHYPHOX_MQTT_USERNAME:-phyphox-iphone-01}"
PHYPHOX_PASS="${PHYPHOX_MQTT_PASSWORD:-replace-with-a-local-phyphox-password}"
BRIDGE_USER="${BRIDGE_MQTT_USERNAME:-bridge}"
BRIDGE_PASS="${BRIDGE_MQTT_PASSWORD:-bridge-dev-password}"
CONTEXT_USER="${CONTEXT_MQTT_USERNAME:-context}"
CONTEXT_PASS="${CONTEXT_MQTT_PASSWORD:-context-dev-password}"
IOTA_USER="${IOTA_MQTT_USERNAME:-iotagent}"
IOTA_PASS="${IOTA_MQTT_PASSWORD:-iotagent-dev-password}"
PROBE_USER="${PROBE_MQTT_USERNAME:-probe}"
PROBE_PASS="${PROBE_MQTT_PASSWORD:-probe-dev-password}"

mkdir -p docker/mosquitto

# Build into passwd.new and swap it in: mosquitto_passwd >= 2.1 refuses -c on an existing
# file, and a failed run must not leave the broker without a password file.
docker run --rm \
  -v "$PWD/docker/mosquitto:/work" \
  -w /work \
  eclipse-mosquitto:2 \
  sh -c "rm -f /work/passwd.new && \
         mosquitto_passwd -b -c /work/passwd.new '${WORKER_USER}' '${WORKER_PASS}' && \
         mosquitto_passwd -b /work/passwd.new '${DEV_USER}' '${DEV_PASS}' && \
         mosquitto_passwd -b /work/passwd.new '${PHYPHOX_USER}' '${PHYPHOX_PASS}' && \
         mosquitto_passwd -b /work/passwd.new '${BRIDGE_USER}' '${BRIDGE_PASS}' && \
         mosquitto_passwd -b /work/passwd.new '${CONTEXT_USER}' '${CONTEXT_PASS}' && \
         mosquitto_passwd -b /work/passwd.new '${IOTA_USER}' '${IOTA_PASS}' && \
         mosquitto_passwd -b /work/passwd.new '${PROBE_USER}' '${PROBE_PASS}' && \
         chown 1883:1883 /work/passwd.new && \
         chmod 644 /work/passwd.new && \
         mv -f /work/passwd.new /work/passwd"

echo "Wrote docker/mosquitto/passwd (worker, ${DEV_USER}, ${PHYPHOX_USER}, ${BRIDGE_USER}, ${CONTEXT_USER}, ${IOTA_USER}, ${PROBE_USER}; readable by the mosquitto user)."
echo "If you add devices, edit docker/mosquitto/acl.conf and re-run this script."
