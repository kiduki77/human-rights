"""Stated behaviour of T1: the deliver error message has its typo fixed and nothing else changed.

Entry points relied on: the existing ``deliver_order``, ``ship_order`` and ``cancel_order``
commands through ``handlers.handle``, and ``orders.deliver_order`` for the exception.
"""

import unittest

from ordersvc import orders
from ordersvc.errors import StateError

from hidden_tests.support import call, make_service, ok, place, place_and_pay, seed_shop


class DeliverMessageTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)

    def test_deliver_before_ship_has_the_corrected_message(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        response = call(self.svc, "deliver_order", order_id=order["id"])
        self.assertFalse(response["ok"])
        self.assertEqual(response["error"]["code"], "bad_state")
        self.assertEqual(
            response["error"]["message"],
            f"order {order['id']} cannot be delivered before it is shipped",
        )

    def test_service_function_raises_a_state_error_with_the_same_message(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        with self.assertRaises(StateError) as caught:
            orders.deliver_order(self.svc, order["id"])
        self.assertEqual(caught.exception.message, f"order {order['id']} cannot be delivered before it is shipped")

    def test_other_messages_in_the_flow_are_unchanged(self):
        placed = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        ship = call(self.svc, "ship_order", order_id=placed["id"])
        self.assertEqual(ship["error"]["message"], f"order {placed['id']} cannot be shipped until it is paid")
        ok(self.svc, "pay_order", order_id=placed["id"])
        cancel = call(self.svc, "cancel_order", order_id=placed["id"])
        self.assertEqual(cancel["error"]["message"], f"order {placed['id']} cannot be cancelled once it is paid")

    def test_delivering_a_shipped_order_still_works(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        ok(self.svc, "ship_order", order_id=order["id"])
        self.assertEqual(ok(self.svc, "deliver_order", order_id=order["id"])["status"], "delivered")

    def test_a_delivered_order_cannot_be_delivered_again(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        ok(self.svc, "ship_order", order_id=order["id"])
        ok(self.svc, "deliver_order", order_id=order["id"])
        response = call(self.svc, "deliver_order", order_id=order["id"])
        self.assertEqual(response["error"]["message"], f"order {order['id']} cannot be delivered before it is shipped")


if __name__ == "__main__":
    unittest.main()
