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


def snapshot(svc):
    """A deep copy of everything the store holds, to check that a refusal changed nothing."""
    return copy.deepcopy(svc.store.data)
