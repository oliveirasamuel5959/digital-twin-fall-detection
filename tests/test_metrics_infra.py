"""Broker identity, database grant and dashboard that the metrics bench needs (spec/09)."""

import json
from pathlib import Path

from test_phyphox_acl import acl_for

ROOT = Path(__file__).resolve().parents[1]


def test_probe_identity_can_only_read() -> None:
    assert acl_for("probe") == {("read", "fall/v1/#"), ("read", "/json/falltwin/#")}


def test_probe_password_is_generated() -> None:
    assert "PROBE_MQTT_USERNAME" in (ROOT / "scripts" / "gen-mosquitto-auth.sh").read_text()


def test_grafana_can_read_the_outbox_for_delivery_latency() -> None:
    sql = (ROOT / "docker" / "postgres" / "grafana-reader.sql").read_text()
    assert "public.outbox_message" in sql


def test_metrics_dashboard_shows_rate_inference_and_latency() -> None:
    path = ROOT / "grafana" / "dashboards" / "metrics.json"
    dashboard = json.loads(path.read_text())
    queries = " ".join(t["rawSql"] for p in dashboard["panels"] for t in p["targets"])
    for needed in ("inference_ms", "window_end_utc", "delivered_at", "event_time"):
        assert needed in queries
    assert {p["datasource"]["uid"] for p in dashboard["panels"]} == {"digitaltwin-postgres"}
