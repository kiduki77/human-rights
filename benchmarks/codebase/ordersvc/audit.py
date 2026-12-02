"""Audit trail. Every public function that changes data records one event."""

import logging

log = logging.getLogger("ordersvc.audit")


def record(svc, action, entity, entity_id, **details):
    event = {
        "id": svc.store.next_id("audit"),
        "at": svc.now(),
        "actor": svc.actor,
        "action": action,
        "entity": entity,
        "entity_id": entity_id,
        "details": details,
    }
    svc.store.data["audit"].append(event)
    log.info("audit action=%s entity=%s id=%s", action, entity, entity_id)
    return event


def events(svc, entity=None, entity_id=None):
    found = []
    for event in svc.store.data["audit"]:
        if entity is not None and event["entity"] != entity:
            continue
        if entity_id is not None and event["entity_id"] != entity_id:
            continue
        found.append(event)
    return found
