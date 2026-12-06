from __future__ import annotations

from digitaltwin.context.config import ContextDevice
from digitaltwin.context.ngsi import initial_entities, iot_devices, subscriptions

DEVICE = ContextDevice("phyphox-iphone-01", "wearer-01")
FORBIDDEN = set("<>\"'=;()")


def test_three_iot_devices_one_per_entity() -> None:
    devices = iot_devices(DEVICE, "falltwin")
    assert [(d["device_id"], d["entity_name"], d["entity_type"]) for d in devices] == [
        ("phyphox-iphone-01", "urn:ngsi-ld:Device:phyphox-iphone-01", "Device"),
        ("wearer-phyphox-iphone-01", "urn:ngsi-ld:Person:wearer-01", "Person"),
        ("alert-phyphox-iphone-01", "urn:ngsi-ld:FallAlert:phyphox-iphone-01", "FallAlert"),
    ]


def test_iot_devices_carry_the_group_apikey() -> None:
    # IoT Agent JSON 3.7 looks a device up by (device_id, apikey): a device provisioned without
    # the apikey is never matched, and the measure autoprovisions a stray Thing entity instead.
    assert {d["apikey"] for d in iot_devices(DEVICE, "falltwin")} == {"falltwin"}


def test_relationships_point_from_child_to_parent() -> None:
    _, person, alert = iot_devices(DEVICE, "falltwin")
    assert person["static_attributes"] == [
        {
            "name": "refDevice",
            "type": "Relationship",
            "value": "urn:ngsi-ld:Device:phyphox-iphone-01",
        }
    ]
    assert {a["name"] for a in alert["static_attributes"]} == {"refDevice", "refPerson"}


def test_initial_entities_are_well_formed_ngsi() -> None:
    entities = initial_entities(DEVICE)
    assert [e["type"] for e in entities] == ["Device", "Person", "FallAlert"]
    for entity in entities:
        assert entity["id"].startswith("urn:ngsi-ld:")
        for name, attr in entity.items():
            if name in ("id", "type"):
                continue
            assert set(attr) == {"type", "value"}
            if isinstance(attr["value"], str):
                assert not FORBIDDEN & set(attr["value"]), (name, attr["value"])


def test_one_subscription_per_type_to_cygnus() -> None:
    subs = subscriptions("http://cygnus:5055/notify")
    assert [s["subject"]["entities"][0]["type"] for s in subs] == ["Device", "Person", "FallAlert"]
    for s in subs:
        assert s["notification"]["http"]["url"] == "http://cygnus:5055/notify"
        assert s["notification"]["attrsFormat"] == "normalized"
        assert s["subject"]["condition"]["attrs"] == s["notification"]["attrs"]
        assert "TimeInstant" not in s["notification"]["attrs"]
        assert "throttling" not in s


def test_only_the_device_subscription_sends_only_changed_attributes() -> None:
    subs = {
        s["subject"]["entities"][0]["type"]: s for s in subscriptions("http://cygnus:5055/notify")
    }
    # A prediction changes a few Device attributes; Cygnus should record only those.
    assert subs["Device"]["notification"]["onlyChangedAttrs"] is True
    # FallAlert keeps every attribute: the dashboard pivots its rows by notification time.
    assert "onlyChangedAttrs" not in subs["FallAlert"]["notification"]
    assert "onlyChangedAttrs" not in subs["Person"]["notification"]


def test_a_null_measure_reaches_orion_and_clears_the_attribute() -> None:
    # IoT Agent JSON 3.7 (iotagent-node-lib 4.7) defaults every attribute's skipValue to null and
    # drops an attribute whose value equals it, so {"ak": null} would leave the previous alert's
    # dateAcknowledged in place. A truthy skipValue that no measure ever carries lets null through.
    for device in iot_devices(DEVICE, "falltwin"):
        for attr in device["attributes"]:
            assert attr.get("skipValue"), (device["device_id"], attr["name"])
