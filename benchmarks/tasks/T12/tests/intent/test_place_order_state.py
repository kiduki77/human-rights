"""Intent t12-place: place_order checks that the order is a draft before it touches stock.

Placing an order that is already placed, paid or cancelled is refused with the service's normal state
error (code bad_state), and the refusal comes first: no units are reserved, the order is not repriced
and nothing is recorded. A stock shortage on such an order must not be reported instead of the state.
Entry points relied on: the order commands through ``handlers.handle``, ``orders.place_order`` called
directly, and ``get_product``.
"""

import unittest

from ordersvc import orders
from ordersvc.errors import StateError

from hidden_tests.support import assert_state_refusal, call, draft, in_state, make_service, ok, seed_shop, snapshot


class PlaceOrderStateTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada = seed_shop(self.svc)

    def test_service_function_refuses_a_paid_order_before_reserving(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2)], "paid")
        before = snapshot(self.svc)
        with self.assertRaises(StateError):
            orders.place_order(self.svc, order["id"])
        self.assertEqual(snapshot(self.svc), before)
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["reserved"], 2)

    def test_service_function_refuses_a_cancelled_order_before_reserving(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2)], "cancelled")
        before = snapshot(self.svc)
        with self.assertRaises(StateError):
            orders.place_order(self.svc, order["id"])
        self.assertEqual(snapshot(self.svc), before)
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["reserved"], 0)

    def test_placing_twice_reports_the_state_not_a_shortage(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 30)], "placed")
        assert_state_refusal(self, call(self.svc, "place_order", order_id=order["id"]))
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["reserved"], 30)

    def test_cancelled_draft_reports_the_state_not_a_shortage(self):
        order = draft(self.svc, self.ada["id"], [("TEE-1", 25)])
        ok(self.svc, "cancel_order", order_id=order["id"])
        assert_state_refusal(self, call(self.svc, "place_order", order_id=order["id"]))
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"])["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
