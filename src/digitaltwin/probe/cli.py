"""``digitaltwin-probe``: record MQTT, the bridge's SSE feed and fall markers (spec/09 I1).

Run it while a bench is under way; press Enter at the start of each real fall; stop with Ctrl-C.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from aiomqtt import Client, MqttError

from digitaltwin.config import Settings
from digitaltwin.probe.records import marker_record, mqtt_record, sse_data, sse_record

SUBSCRIPTIONS = ("fall/v1/#", "/json/falltwin/#")
RECONNECT_DELAY_S = 1.0


class Log:
    """Append records to probe.jsonl; shared by the MQTT loop and the two reader threads."""

    def __init__(self, path: Path) -> None:
        self._handle = path.open("a")
        self._lock = threading.Lock()
        self.counts: dict[str, int] = {}

    def write(self, record: dict[str, Any]) -> None:
        with self._lock:
            self._handle.write(json.dumps(record) + "\n")
            self._handle.flush()
            self.counts[record["kind"]] = self.counts.get(record["kind"], 0) + 1


def read_sse(url: str, log: Log) -> None:
    while True:
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                for data in sse_data(response):
                    log.write(sse_record(data, time.time_ns()))
        except OSError as exc:
            print(f"bridge SSE unavailable ({exc}); retrying", file=sys.stderr)
        time.sleep(RECONNECT_DELAY_S)


def read_markers(log: Log) -> None:
    for _ in sys.stdin:
        log.write(marker_record(time.time_ns()))
        print("fall onset marked", file=sys.stderr)


def orion_subscriptions(url: str) -> list[dict[str, Any]] | None:
    """Orion's notification counters, or None when the fiware profile is not running."""
    request = urllib.request.Request(
        f"{url}/v2/subscriptions",
        headers={"Fiware-Service": "falldetection", "Fiware-ServicePath": "/"},
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            return json.load(response)
    except (OSError, ValueError):
        return None


async def read_mqtt(log: Log, settings: Settings, username: str, password: str) -> None:
    while True:
        try:
            async with Client(
                hostname=settings.mqtt_host,
                port=settings.mqtt_port,
                username=username,
                password=password,
            ) as client:
                for topic in SUBSCRIPTIONS:
                    await client.subscribe(topic, qos=1)
                print(f"recording {', '.join(SUBSCRIPTIONS)}", file=sys.stderr)
                async for message in client.messages:
                    log.write(
                        mqtt_record(
                            str(message.topic), message.payload, time.time_ns(), message.retain
                        )
                    )
        except (MqttError, OSError) as exc:
            print(f"MQTT unavailable ({exc}); retrying", file=sys.stderr)
            await asyncio.sleep(RECONNECT_DELAY_S)


def main(argv: list[str] | None = None) -> int:
    settings = Settings()
    parser = argparse.ArgumentParser(description="Record a metrics bench (spec/09).")
    parser.add_argument("--out", type=Path, required=True, help="bench folder under data/bench/")
    parser.add_argument(
        "--bridge-url", default=f"http://127.0.0.1:{os.environ.get('BRIDGE_PORT', '8090')}"
    )
    parser.add_argument("--orion-url", default=settings.orion_url)
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    log = Log(args.out / "probe.jsonl")
    before = orion_subscriptions(args.orion_url)
    threading.Thread(
        target=read_sse, args=(f"{args.bridge_url}/api/events", log), daemon=True
    ).start()
    threading.Thread(target=read_markers, args=(log,), daemon=True).start()
    print("press Enter at the start of each fall; Ctrl-C to stop", file=sys.stderr)
    try:
        asyncio.run(
            read_mqtt(
                log,
                settings,
                os.environ.get("PROBE_MQTT_USERNAME", "probe"),
                os.environ.get("PROBE_MQTT_PASSWORD", "probe-dev-password"),
            )
        )
    except KeyboardInterrupt:
        pass
    finally:
        if before is not None:
            after = orion_subscriptions(args.orion_url)
            (args.out / "orion.json").write_text(json.dumps({"before": before, "after": after}))
        print(f"recorded {log.counts}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
