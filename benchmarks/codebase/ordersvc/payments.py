"""Payments. The gateway is faked; a real one would call the card processor."""

import logging

from . import audit, orders
from .errors import NotFoundError, PaymentError, StateError

log = logging.getLogger("ordersvc.payments")

DECLINED_TOKEN = "tok_decline"


class FakeGateway:
    """Stands in for the card processor. Records what it was asked to do."""

    def __init__(self):
        self.charges = []
        self.refunds = []

    def charge(self, amount_cents, token):
        if token == DECLINED_TOKEN:
            raise PaymentError("card was declined")
        reference = f"ch_{len(self.charges) + 1:04d}"
        self.charges.append({"reference": reference, "amount_cents": amount_cents, "token": token})
        return reference

    def refund(self, reference, amount_cents):
        refund_reference = f"re_{len(self.refunds) + 1:04d}"
        self.refunds.append({"reference": refund_reference, "charge": reference, "amount_cents": amount_cents})
        return refund_reference


def pay_order(svc, order_id, token="tok_visa", method="card"):
    order = orders.get_order(svc, order_id)
    if order["status"] != orders.PLACED:
        raise StateError(f"order {order['id']} cannot be paid while it is {order['status']}")
    reference = svc.gateway.charge(order["total_cents"], token)
    payment = {
        "id": svc.store.next_id("payment"),
        "order_id": order["id"],
        "amount_cents": order["total_cents"],
        "method": method,
        "reference": reference,
        "created_at": svc.now(),
    }
    svc.store.put("payments", payment)
    order["status"] = orders.PAID
    order["paid_at"] = svc.now()
    audit.record(svc, "payment.captured", "payment", payment["id"], order_id=order["id"], amount_cents=payment["amount_cents"])
    log.info("payment_captured payment=%s order=%s amount=%s", payment["id"], order["id"], payment["amount_cents"])
    return payment


def payment_for_order(svc, order_id):
    for payment in svc.store.collection("payments").values():
        if payment["order_id"] == order_id:
            return payment
    raise NotFoundError(f"order {order_id} has no payment")
