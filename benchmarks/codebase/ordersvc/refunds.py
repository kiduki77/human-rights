"""Refunds of paid orders."""

import logging

from . import audit, notifications, orders, payments
from .errors import StateError

log = logging.getLogger("ordersvc.refunds")

REFUNDABLE = (orders.PAID, orders.SHIPPED, orders.DELIVERED)


def record_refund(svc, order, payment, amount_cents, reason):
    """Send the money back and write the refund record. Does not touch stock."""
    reference = svc.gateway.refund(payment["reference"], amount_cents)
    refund = {
        "id": svc.store.next_id("refund"),
        "order_id": order["id"],
        "payment_id": payment["id"],
        "amount_cents": amount_cents,
        "reason": reason,
        "reference": reference,
        "created_at": svc.now(),
    }
    svc.store.put("refunds", refund)
    order["refunded_cents"] += amount_cents
    audit.record(svc, "refund.issued", "refund", refund["id"], order_id=order["id"], amount_cents=amount_cents)
    log.info("refund_issued refund=%s order=%s amount=%s", refund["id"], order["id"], amount_cents)
    return refund


def refund_order(svc, order_id, reason=""):
    """Refund whatever has not been refunded yet and close the order as refunded."""
    order = orders.get_order(svc, order_id)
    if order["status"] not in REFUNDABLE:
        raise StateError(f"order {order['id']} cannot be refunded while it is {order['status']}")
    payment = payments.payment_for_order(svc, order["id"])
    remaining = payment["amount_cents"] - order["refunded_cents"]
    if remaining <= 0:
        raise StateError(f"order {order['id']} is already fully refunded")
    was_paid_only = order["status"] == orders.PAID
    refund = record_refund(svc, order, payment, remaining, reason)
    if was_paid_only:
        # Nothing has left the warehouse yet, so the reservation can go.
        orders.release_reservations(svc, order)
    order["status"] = orders.REFUNDED
    audit.record(svc, "order.refunded", "order", order["id"], amount_cents=remaining)
    notifications.order_event(svc, order, "order_refunded", amount_cents=remaining)
    return refund


def list_refunds(svc, order_id=None):
    found = []
    for refund in svc.store.collection("refunds").values():
        if order_id is not None and refund["order_id"] != order_id:
            continue
        found.append(refund)
    return sorted(found, key=lambda r: r["id"])
