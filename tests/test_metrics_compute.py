"""The numbers the PEL220 report quotes: each test pins one definition from spec/09."""

import json

import pytest

from digitaltwin.metrics import compute
from digitaltwin.metrics.report import metric
from digitaltwin.metrics.stats import summarize


def test_percentiles_interpolate_and_count():
    stats = summarize([10, 20, 30, 40, 50])
    assert (stats["p50"], stats["p95"], stats["max"], stats["mean"], stats["n"]) == (
        30,
        48,
        50,
        30,
        5,
    )
    assert summarize([]) is None


def sample(seq, t, received=None, boot="b"):
    return {
        "device_id": "d",
        "boot_id": boot,
        "seq": seq,
        "event_time": t,
        "received_at": t + 0.01 if received is None else received,
    }


def test_rate_gaps_and_breaks_come_from_sequence_and_sensor_time():
    samples = [sample(0, 0.0), sample(1, 0.04), sample(2, 0.08), sample(4, 0.16), sample(5, 0.2)]

    result = compute.acquisition(samples, [])

    assert result["rate_hz"] == pytest.approx(4 / 0.2)
    assert result["breaks"] == 1
    # The jump over the missing seq is a break, not an inter-sample interval.
    assert result["intervals_ms"] == pytest.approx([40, 40, 40])
    assert result["received_ratio"] == pytest.approx(5 / 6)


def mqtt(topic, recv_s, size=100, **body):
    return {
        "kind": "mqtt",
        "recv_ns": int(recv_s * 1e9),
        "topic": topic,
        "bytes": size,
        "payload": json.dumps(body),
        "device_id": body.get("device_id"),
        "seq": body.get("seq"),
        "prediction_id": body.get("prediction_id"),
    }


def test_redelivered_samples_are_duplicates():
    topic = "fall/v1/devices/d/telemetry"
    probe = [
        mqtt(topic, 1.0, device_id="d", boot_id="b", seq=1),
        mqtt(topic, 1.1, device_id="d", boot_id="b", seq=1),
        mqtt(topic, 1.2, device_id="d", boot_id="b2", seq=1),
    ]

    assert compute.acquisition([sample(0, 0), sample(1, 0.04)], probe)["duplicates"] == 1


def test_topic_cost_adds_mqtt_overhead_and_skips_retained_replays():
    topic = "fall/v1/devices/d/telemetry"
    replayed = mqtt("fall/v1/devices/d/alert", 0.5) | {"retain": True}

    volume = compute.topic_volume([mqtt(topic, 1, 100), mqtt(topic, 2, 100), replayed], 10.0)

    assert list(volume) == ["telemetry"]
    overhead = 2 + 2 + len(topic) + 2 + 4
    assert volume["telemetry"]["overhead"] == overhead
    assert volume["telemetry"]["msg_per_s"] == pytest.approx(0.2)
    assert volume["telemetry"]["mb_per_hour"] == pytest.approx(2 * (100 + overhead) * 360 / 1e6)


def sse(recv_s, alert_id=None, count=0):
    alert = None if alert_id is None else {"id": alert_id, "prediction_count": count}
    return {
        "kind": "sse",
        "recv_ns": int(recv_s * 1e9),
        "payload": json.dumps({"device_id": "d", "alert": alert}),
    }


def fall_prediction(created, window_end):
    return {"device_id": "d", "label": True, "created_at": created, "window_end_utc": window_end}


def test_pipeline_latency_runs_from_the_last_sample_to_the_screen():
    probe = [sse(0), sse(10.3, "a", 1), sse(11), sse(14.2, "a", 2)]
    predictions = [fall_prediction(10.1, 10.0), fall_prediction(14.1, 14.0)]

    # The snapshot at 11 s repeats nothing new and matches no prediction.
    assert compute.pipeline_latency(probe, predictions) == pytest.approx([0.3, 0.2])


def test_an_alert_already_open_when_recording_starts_is_not_an_arrival():
    probe = [sse(100, "old", 3), sse(101, "old", 3)]

    assert compute.alert_changes(probe) == []


def test_detection_counts_missed_falls_and_false_alerts():
    changes = [12.0, 16.0, 500.0]

    result = compute.detection(changes, onsets=[2.0, 200.0], horizon_s=30, duration_s=3600)

    assert result["recall"] == 0.5
    assert result["latencies_s"] == [10.0]
    assert result["false_alerts"] == 1
    assert result["false_alerts_per_hour"] == pytest.approx(3600 / (3600 - 60))


def test_resources_average_each_container_in_mib():
    rows = [
        {"container": "worker", "cpu_percent": "10.0%", "mem_usage": "100MiB / 8GiB"},
        {"container": "worker", "cpu_percent": "30.0%", "mem_usage": "1GiB / 8GiB"},
    ]

    worker = compute.resources(rows)["worker"]

    assert worker == {"mem_mean": 562.0, "mem_max": 1024.0, "cpu_mean": 20.0, "cpu_max": 30.0}


def test_context_lag_is_cygnus_receive_minus_iot_agent_stamp():
    md = json.dumps([{"name": "TimeInstant", "value": "1970-01-01T00:00:10.000Z"}])
    rows = [{"table": "device", "recvtimets": "10250", "attrmd": md}]

    assert compute.context_lag(rows) == pytest.approx([0.25])


def test_notification_loss_compares_sent_with_stored():
    def subscription(sent):
        return {
            "id": "s1",
            "subject": {"entities": [{"type": "Device"}]},
            "notification": {"timesSent": sent},
        }

    orion = {"before": [subscription(2)], "after": [subscription(7)]}
    rows = [{"table": "device", "recvtimets": str(t), "attrmd": "[]"} for t in (1, 1, 2, 3, 4)]

    assert compute.notification_loss(orion, rows) == {"device": 1}


def test_unchanged_attributes_do_not_count_as_context_lag():
    def row(attr_time):
        md = json.dumps([{"name": "TimeInstant", "value": attr_time}])
        return {"table": "person", "entityid": "p", "recvtimets": "10250", "attrmd": md}

    rows = [row("1970-01-01T00:00:01.000Z"), row("1970-01-01T00:00:10.000Z")]

    assert compute.context_lag(rows) == pytest.approx([0.25])


def test_rates_ignore_the_idle_time_around_the_workload():
    topic = "fall/v1/devices/d/telemetry"
    probe = [sse(0), mqtt(topic, 30), mqtt(topic, 90), sse(120)]

    assert compute.active_duration(probe) == pytest.approx(60)


def test_a_measured_zero_still_gets_a_verdict():
    row = metric("lost", "count", value=0, target="0", passes=lambda v: v <= 0)

    assert row["result"] == "pass"
