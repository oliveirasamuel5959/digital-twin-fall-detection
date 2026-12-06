import pytest

from digitaltwin.topics import (
    ALERT_TOPIC,
    INFERENCE_TOPIC,
    TELEMETRY_TOPIC,
    alert_topic,
    inference_topic,
    parse_alert_topic,
    parse_inference_topic,
    parse_telemetry_topic,
    telemetry_topic,
)


def test_build_telemetry_topic():
    assert telemetry_topic("demo-esp32-01") == "fall/v1/devices/demo-esp32-01/telemetry"


def test_build_inference_topic():
    assert inference_topic("demo-esp32-01") == "fall/v1/devices/demo-esp32-01/inference"


def test_parse_telemetry_topic():
    assert parse_telemetry_topic("fall/v1/devices/demo-esp32-01/telemetry") == "demo-esp32-01"


def test_parse_inference_topic():
    assert parse_inference_topic("fall/v1/devices/demo-esp32-01/inference") == "demo-esp32-01"


def test_build_parse_round_trip():
    assert parse_telemetry_topic(telemetry_topic("abc-123")) == "abc-123"
    assert parse_inference_topic(inference_topic("abc-123")) == "abc-123"


@pytest.mark.parametrize(
    "topic",
    [
        "fall/v1/devices/demo-esp32-01/inference",  # wrong terminal for telemetry
        "fall/v1/devices//telemetry",  # empty device segment
        "fall/v2/devices/demo-esp32-01/telemetry",  # wrong version
        "devices/demo-esp32-01/telemetry",  # missing base
        "fall/v1/devices/demo-esp32-01/telemetry/extra",  # trailing segment
    ],
)
def test_parse_telemetry_rejects_malformed(topic):
    with pytest.raises(ValueError):
        parse_telemetry_topic(topic)


@pytest.mark.parametrize(
    "topic",
    [
        "fall/v1/devices/demo-esp32-01/telemetry",  # wrong terminal for inference
        "fall/v1/devices//inference",
        "fall/v1/devices/demo-esp32-01/inference/extra",
    ],
)
def test_parse_inference_rejects_malformed(topic):
    with pytest.raises(ValueError):
        parse_inference_topic(topic)


def test_templates_are_the_canonical_wire_topics():
    assert TELEMETRY_TOPIC == "fall/v1/devices/{device_id}/telemetry"
    assert INFERENCE_TOPIC == "fall/v1/devices/{device_id}/inference"


def test_alert_topic_round_trip():
    assert ALERT_TOPIC == "fall/v1/devices/{device_id}/alert"
    assert alert_topic("phyphox-iphone-01") == "fall/v1/devices/phyphox-iphone-01/alert"
    assert parse_alert_topic(alert_topic("abc-123")) == "abc-123"


@pytest.mark.parametrize(
    "topic",
    ["fall/v1/devices/x/telemetry", "fall/v1/devices//alert", "fall/v1/devices/a/b/alert"],
)
def test_parse_alert_topic_rejects(topic):
    with pytest.raises(ValueError):
        parse_alert_topic(topic)
