"""Helpers for the hidden tests.

Uses only the surface the README documents: ``Service.in_memory``, ``FixedClock``
and ``handlers.handle``. The grader copies this tests folder into the codebase as
``hidden_tests`` and runs it from the codebase root.
"""

import copy

from ordersvc import handlers
from ordersvc.clock import FixedClock
from ordersvc.service import Service


def make_service():
    return Service.in_memory(clock=FixedClock())


def call(svc, command, **params):
    return handlers.handle(svc, dict(params, command=command))


def ok(svc, command, **params):
    response = call(svc, command, **params)
    assert response["ok"], response
    return response["result"]


def seed_shop(svc):
    """One customer (Ada) and two products with plenty of stock."""
    ada = ok(svc, "create_customer", name="Ada", email="ada@example.com")
    ok(svc, "create_product", sku="MUG-1", name="Mug", price_cents=1250, on_hand=50)
    ok(svc, "create_product", sku="TEE-1", name="T-shirt", price_cents=2000, on_hand=20)
    return ada


def draft(svc, customer_id, items):
    """A draft order holding ``items`` = [(sku, quantity), ...]."""
    order = ok(svc, "create_order", customer_id=customer_id)
    for sku, quantity in items:
        ok(svc, "add_line", order_id=order["id"], sku=sku, quantity=quantity)
    return ok(svc, "get_order", order_id=order["id"])


def placed(svc, customer_id, items):
    order = draft(svc, customer_id, items)
    return ok(svc, "place_order", order_id=order["id"])


def paid(svc, customer_id, items):
    order = placed(svc, customer_id, items)
    ok(svc, "pay_order", order_id=order["id"])
    return ok(svc, "get_order", order_id=order["id"])


def in_state(svc, customer_id, items, status):
    """An order brought to ``status`` through the normal commands."""
    if status == "draft":
        return draft(svc, customer_id, items)
    if status == "cancelled_draft":
        order = draft(svc, customer_id, items)
        return ok(svc, "cancel_order", order_id=order["id"])
    if status == "cancelled":
        order = placed(svc, customer_id, items)
        return ok(svc, "cancel_order", order_id=order["id"])
    if status == "placed":
        return placed(svc, customer_id, items)
    order = paid(svc, customer_id, items)
    if status == "paid":
        return order
    if status == "refunded":
        ok(svc, "refund_order", order_id=order["id"])
        return ok(svc, "get_order", order_id=order["id"])
    ok(svc, "ship_order", order_id=order["id"])
    if status == "shipped":
        return ok(svc, "get_order", order_id=order["id"])
    if status == "refunded_after_shipping":
        ok(svc, "refund_order", order_id=order["id"])
        return ok(svc, "get_order", order_id=order["id"])
    ok(svc, "deliver_order", order_id=order["id"])
    return ok(svc, "get_order", order_id=order["id"])


def snapshot(svc):
    """A deep copy of everything the store holds and of what the gateway was asked to do,
    to check that a refusal changed nothing."""
    return copy.deepcopy(
        {"store": svc.store.data, "charges": svc.gateway.charges, "refunds": svc.gateway.refunds}
    )


def assert_state_refusal(case, response):
    """The command was refused with the service's normal state error."""
    case.assertFalse(response["ok"], response)
    case.assertEqual(response["error"]["code"], "bad_state", response)
    case.assertTrue(response["error"]["message"])
