# ESP32 Firmware

Purpose: specify the real-device publisher interface and hardware verification for the first target.

## Target and responsibilities

- Target an ESP32 DevKit board with an MPU6050 connected over I²C.
- Use the Arduino framework with PlatformIO. Document the selected/default I²C pins and make them configurable for board variants.
- Read acceleration and gyroscope values, convert to acceleration in m/s² and angular velocity in rad/s, and publish the shared telemetry JSON contract at the configured sample rate.
- Connect to Wi-Fi and the LAN-accessible Mosquitto broker using a per-device identity and credentials. Do not commit real Wi-Fi/MQTT secrets; provide an example secrets/config template and document local provisioning.
- Acquire UTC wall time using NTP. If time is unavailable, do not silently publish a fabricated UTC value; define an explicit reconnect/buffer/error behavior during implementation.
- Generate a new boot ID on startup and increase `seq` monotonically within that boot. Use the shared topic `fall/v1/devices/{device_id}/telemetry` and QoS 1.

## Hardware and axis documentation

Document the exact board target, MPU6050 module, I²C address/pins, axis orientation, mounting convention, and any calibration assumptions. Sensor range, offsets, and conversion factors must be checked against the device configuration and aligned with the real model manifest before real inference is enabled.

## Acceptance criteria

- PlatformIO compiles the firmware for the documented ESP32 target.
- Captured MQTT messages validate against the same Pydantic contract used by the simulator.
- Sequence is monotonic within a boot and a restart produces a different boot ID.
- Values use declared SI units and axis convention; sampling cadence is stable within a documented tolerance.
- UTC timestamp behavior is explicit when NTP is unavailable.
- Device credentials are not stored in version control, and broker ACLs confine the device to its telemetry topic and required connection permissions.
