"""Outgoing customer messages.

Nothing is sent from here. Messages are queued in the outbox and a separate
mailer job (not part of this package) picks up the pending ones.
"""

import logging

from . import audit, customers
from .errors import NotFoundError, StateError
from .money import format_cents

log = logging.getLogger("ordersvc.notifications")

TEMPLATES = {
    "order_placed": ("Order {order_id} received", "Thank you. Your order total is {total}."),
    "order_shipped": ("Order {order_id} is on its way", "Your order has left our warehouse."),
    "order_delivered": ("Order {order_id} was delivered", "We hope you enjoy it."),
    "order_cancelled": ("Order {order_id} was cancelled", "No charge was made for this order."),
    "order_refunded": ("Refund for order {order_id}", "We have returned {amount} to your card."),
}


def _outbox(svc):
    return svc.store.data.setdefault("outbox", [])


def queue(svc, kind, customer_id, **fields):
    subject, body = TEMPLATES[kind]
    customer = customers.get_customer(svc, customer_id)
    message = {
        "id": svc.store.next_id("outbox"),
        "kind": kind,
        "to": customer["email"],
        "subject": subject.format(**fields),
        "body": body.format(**fields),
        "created_at": svc.now(),
        "sent_at": None,
    }
    _outbox(svc).append(message)
    log.info("message_queued message=%s kind=%s customer=%s", message["id"], kind, customer_id)
    return message


def order_event(svc, order, kind, **extra):
    """Queue the standard message for something that happened to an order."""
    fields = {
        "order_id": order["id"],
        "total": format_cents(order["total_cents"]),
        "amount": format_cents(extra.get("amount_cents", 0)),
    }
    return queue(svc, kind, order["customer_id"], **fields)


def pending(svc):
    return [m for m in _outbox(svc) if m["sent_at"] is None]


def mark_sent(svc, message_id):
    for message in _outbox(svc):
        if message["id"] == message_id:
            if message["sent_at"] is not None:
                raise StateError(f"message {message_id} was already sent")
            message["sent_at"] = svc.now()
            audit.record(svc, "message.sent", "message", message_id, kind=message["kind"])
            log.info("message_sent message=%s", message_id)
            return message
    raise NotFoundError(f"message {message_id} not found")
