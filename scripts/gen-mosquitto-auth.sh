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

mkdir -p docker/mosquitto

docker run --rm \
  -v "$PWD/docker/mosquitto:/work" \
  -w /work \
  eclipse-mosquitto:2 \
  sh -c "mosquitto_passwd -b -c /work/passwd '${WORKER_USER}' '${WORKER_PASS}' && \
         mosquitto_passwd -b /work/passwd '${DEV_USER}' '${DEV_PASS}' && \
         chown 1883:1883 /work/passwd && \
         chmod 644 /work/passwd"

echo "Wrote docker/mosquitto/passwd (worker + ${DEV_USER}, readable by the mosquitto user)."
echo "If you add devices, edit docker/mosquitto/acl.conf and re-run this script."
