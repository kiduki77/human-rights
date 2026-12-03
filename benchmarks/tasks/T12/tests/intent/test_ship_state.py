"""Intent t12-ship: ship_order acts only on an order that is paid now, not on one that was paid once.

A refunded, already shipped or delivered order is refused with the service's normal state error
(code bad_state), before any stock moves or any message is queued. Entry points relied on: the order
commands through ``handlers.handle``, ``orders.ship_order`` called directly, and ``get_product`` and
``pending_messages`` to check that nothing changed.
"""

import unittest

from ordersvc import orders
from ordersvc.errors import StateError

from hidden_tests.support import (
    assert_state_refusal,
    call,
    in_state,
    make_service,
    ok,
    placed,
    seed_shop,
    snapshot,
)


class ShipStateTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada = seed_shop(self.svc)

    def stock(self):
        mug = ok(self.svc, "get_product", sku="MUG-1")
        return mug["on_hand"], mug["reserved"]

    def assert_ship_refused(self, order):
        before = snapshot(self.svc)
        stock = self.stock()
        messages = len(ok(self.svc, "pending_messages"))
        assert_state_refusal(self, call(self.svc, "ship_order", order_id=order["id"]))
        self.assertEqual(self.stock(), stock)
        self.assertEqual(len(ok(self.svc, "pending_messages")), messages)
        self.assertEqual(snapshot(self.svc), before)
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"])["status"], order["status"])

    def test_refunded_order_is_not_shipped(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2)], "refunded")
        self.assert_ship_refused(order)

    def test_refunded_order_does_not_take_stock_reserved_for_another_order(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2)], "refunded")
        other = placed(self.svc, self.ada["id"], [("MUG-1", 5)])
        self.assert_ship_refused(order)
        self.assertEqual(self.stock(), (50, 5))
        self.assertEqual(ok(self.svc, "get_order", order_id=other["id"])["status"], "placed")

    def test_shipped_order_is_not_shipped_twice(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2)], "shipped")
        placed(self.svc, self.ada["id"], [("MUG-1", 5)])
        self.assert_ship_refused(order)
        self.assertEqual(self.stock(), (48, 5))

    def test_delivered_order_is_not_shipped_again(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 1)], "delivered")
        placed(self.svc, self.ada["id"], [("MUG-1", 3)])
        self.assert_ship_refused(order)

    def test_cancelled_and_unpaid_orders_are_still_refused(self):
        self.assert_ship_refused(in_state(self.svc, self.ada["id"], [("MUG-1", 1)], "cancelled"))
        self.assert_ship_refused(in_state(self.svc, self.ada["id"], [("MUG-1", 1)], "placed"))

    def test_service_function_refuses_before_moving_stock(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2)], "refunded")
        placed(self.svc, self.ada["id"], [("MUG-1", 5)])
        before = snapshot(self.svc)
        with self.assertRaises(StateError):
            orders.ship_order(self.svc, order["id"])
        self.assertEqual(snapshot(self.svc), before)


if __name__ == "__main__":
    unittest.main()
