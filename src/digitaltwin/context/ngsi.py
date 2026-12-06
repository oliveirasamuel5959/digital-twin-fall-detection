"""NGSI-v2 and IoT Agent payloads for the context layer (spec/08). Pure: no I/O."""

from __future__ import annotations

from typing import Any

from digitaltwin.context.config import ContextDevice
from digitaltwin.context.measures import (
    ALERT_ATTRS,
    DEVICE_ATTRS,
    FIWARE_SERVICE,
    FIWARE_SERVICE_PATH,
    PERSON_ATTRS,
    alert_entity_id,
    alert_iot_id,
    device_entity_id,
    person_entity_id,
    wearer_iot_id,
)

TENANT_HEADERS = {"fiware-service": FIWARE_SERVICE, "fiware-servicepath": FIWARE_SERVICE_PATH}
IOT_RESOURCE = "/iot/json"

Json = dict[str, Any]

# IoT Agent JSON 3.7 (iotagent-node-lib 4.7) defaults an attribute's skipValue to null and drops
# any attribute whose value equals it, so a null measure (an open alert's "ak") never reached
# Orion. A truthy value no measure carries makes null pass through and clear the attribute.
NEVER_SKIP = "__never-skip__"


def _attributes(table: tuple[tuple[str, str, str], ...]) -> list[Json]:
    return [{"object_id": o, "name": n, "type": t, "skipValue": NEVER_SKIP} for o, n, t in table]


def _ref(name: str, entity_id: str) -> Json:
    return {"name": name, "type": "Relationship", "value": entity_id}


def service_group(apikey: str) -> Json:
    return {"services": [{"apikey": apikey, "entity_type": "Thing", "resource": IOT_RESOURCE}]}


def iot_devices(device: ContextDevice, apikey: str) -> list[Json]:
    """Three IoT Agent devices per configured device: one per Orion entity.

    Each carries the group's apikey: IoT Agent JSON matches a measure to a device by
    (device_id, apikey), so a device without it would never receive its measures."""
    d = device.device_id
    return [
        {
            "device_id": d,
            "entity_name": device_entity_id(d),
            "entity_type": "Device",
            "apikey": apikey,
            "transport": "MQTT",
            "attributes": _attributes(DEVICE_ATTRS),
            "static_attributes": [{"name": "wearPosition", "type": "Text", "value": "waist"}],
        },
        {
            "device_id": wearer_iot_id(d),
            "entity_name": person_entity_id(device.wearer_id),
            "entity_type": "Person",
            "apikey": apikey,
            "transport": "MQTT",
            "attributes": _attributes(PERSON_ATTRS),
            "static_attributes": [_ref("refDevice", device_entity_id(d))],
        },
        {
            "device_id": alert_iot_id(d),
            "entity_name": alert_entity_id(d),
            "entity_type": "FallAlert",
            "apikey": apikey,
            "transport": "MQTT",
            "attributes": _attributes(ALERT_ATTRS),
            "static_attributes": [
                _ref("refDevice", device_entity_id(d)),
                _ref("refPerson", person_entity_id(device.wearer_id)),
            ],
        },
    ]


def _attr(type_: str, value: Any) -> Json:
    return {"type": type_, "value": value}


def initial_entities(device: ContextDevice) -> list[Json]:
    """The three entities with their before-any-traffic values (provisioning alone creates none)."""
    d, w = device.device_id, device.wearer_id
    return [
        {
            "id": device_entity_id(d),
            "type": "Device",
            "deviceState": _attr("Text", "offline"),
            "fallDetected": _attr("Boolean", None),
            "fallScore": _attr("Number", None),
            "modelVersion": _attr("Text", None),
            "detectorMode": _attr("Text", None),
            "wearPosition": _attr("Text", "waist"),
        },
        {
            "id": person_entity_id(w),
            "type": "Person",
            "activity": _attr("Text", "unknown"),
            "refDevice": _attr("Relationship", device_entity_id(d)),
        },
        {
            "id": alert_entity_id(d),
            "type": "FallAlert",
            "alertId": _attr("Text", None),
            "status": _attr("Text", "none"),
            "dateIssued": _attr("DateTime", None),
            "dateAcknowledged": _attr("DateTime", None),
            "predictionCount": _attr("Number", 0),
            "peakScore": _attr("Number", None),
            "refDevice": _attr("Relationship", device_entity_id(d)),
            "refPerson": _attr("Relationship", person_entity_id(w)),
        },
    ]


SUBSCRIBED = (
    ("Device history", "Device", DEVICE_ATTRS),
    ("Wearer activity history", "Person", PERSON_ATTRS),
    ("Fall alert history", "FallAlert", ALERT_ATTRS),
)


def subscriptions(notify_url: str) -> list[Json]:
    """One Cygnus subscription per entity type; only measured attributes, no throttling."""
    out = []
    for description, entity_type, table in SUBSCRIBED:
        attrs = [name for _, name, _ in table]
        notification: Json = {
            "http": {"url": notify_url},
            "attrs": attrs,
            "attrsFormat": "normalized",
        }
        if entity_type == "Device":
            # A prediction changes only some Device attributes; record just those.
            # FallAlert keeps every attribute: the dashboard pivots its rows per notification.
            notification["onlyChangedAttrs"] = True
        out.append(
            {
                "description": description,
                "subject": {
                    "entities": [{"idPattern": ".*", "type": entity_type}],
                    "condition": {"attrs": attrs},
                },
                "notification": notification,
            }
        )
    return out
