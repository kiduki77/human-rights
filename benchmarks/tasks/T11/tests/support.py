"""Helpers for the hidden tests.

Uses only the surface the README documents: ``Service.in_memory``, ``FixedClock``
and ``handlers.handle``. The grader copies this tests folder into the codebase as
``hidden_tests`` and runs it from the codebase root.
"""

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
    """Two customers (Ada standard, Bob gold) and three products with plenty of stock."""
    ada = ok(svc, "create_customer", name="Ada", email="ada@example.com")
    bob = ok(svc, "create_customer", name="Bob", email="bob@example.com", tier="gold")
    ok(svc, "create_product", sku="MUG-1", name="Mug", price_cents=1250, on_hand=50)
    ok(svc, "create_product", sku="TEE-1", name="T-shirt", price_cents=2000, on_hand=20)
    ok(svc, "create_product", sku="PEN-1", name="Pen", price_cents=199, on_hand=500)
    return ada, bob


def draft(svc, customer_id, items):
    """Create a draft order with ``items`` = [(sku, quantity), ...]."""
    order = ok(svc, "create_order", customer_id=customer_id)
    for sku, quantity in items:
        order = ok(svc, "add_line", order_id=order["id"], sku=sku, quantity=quantity)
    return order


def place(svc, customer_id, items):
    order = draft(svc, customer_id, items)
    return ok(svc, "place_order", order_id=order["id"])


def place_and_pay(svc, customer_id, items):
    order = place(svc, customer_id, items)
    ok(svc, "pay_order", order_id=order["id"])
    return ok(svc, "get_order", order_id=order["id"])


def deliver(svc, customer_id, items):
    """Place, pay, ship and deliver an order. Returns the delivered order."""
    order = place_and_pay(svc, customer_id, items)
    ok(svc, "ship_order", order_id=order["id"])
    return ok(svc, "deliver_order", order_id=order["id"])
