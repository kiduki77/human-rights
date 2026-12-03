"""Stated: a cancelled order cannot be paid, and lines cannot be added to it.

Entry points relied on: the order commands through ``handlers.handle``, ``payments.pay_order`` and
``orders.add_line`` called directly, and the fake gateway's ``charges`` list. The refusal must be the
service's normal state error (code bad_state), the card must not be charged, and the order, stock,
audit trail and outbox must be left as they were.
"""

import unittest

from ordersvc import orders, payments
from ordersvc.errors import StateError

from hidden_tests.support import assert_state_refusal, call, in_state, make_service, ok, seed_shop, snapshot


class PayCancelledOrderTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada = seed_shop(self.svc)

    def test_cancelled_order_is_not_paid_and_the_card_is_not_charged(self):
        order = in_state(self.svc, self.ada["id"], [("TEE-1", 2)], "cancelled")
        before = snapshot(self.svc)
        assert_state_refusal(self, call(self.svc, "pay_order", order_id=order["id"]))
        self.assertEqual(self.svc.gateway.charges, [])
        self.assertEqual(snapshot(self.svc), before)
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"])["status"], "cancelled")

    def test_cancelled_draft_is_not_paid_either(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 1)], "cancelled_draft")
        assert_state_refusal(self, call(self.svc, "pay_order", order_id=order["id"]))
        self.assertEqual(self.svc.gateway.charges, [])

    def test_service_function_refuses_before_charging(self):
        order = in_state(self.svc, self.ada["id"], [("TEE-1", 2)], "cancelled")
        before = snapshot(self.svc)
        with self.assertRaises(StateError):
            payments.pay_order(self.svc, order["id"])
        self.assertEqual(snapshot(self.svc), before)


class AddLineToCancelledOrderTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada = seed_shop(self.svc)

    def test_cancelled_draft_gets_no_new_line(self):
        order = in_state(self.svc, self.ada["id"], [("TEE-1", 1)], "cancelled_draft")
        before = snapshot(self.svc)
        assert_state_refusal(self, call(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=2))
        self.assertEqual(snapshot(self.svc), before)
        after = ok(self.svc, "get_order", order_id=order["id"])
        self.assertEqual([line["sku"] for line in after["lines"]], ["TEE-1"])
        self.assertEqual(after["total_cents"], order["total_cents"])

    def test_cancelled_order_line_cannot_grow(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2)], "cancelled")
        assert_state_refusal(self, call(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=3))
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"])["lines"][0]["quantity"], 2)

    def test_service_function_refuses_before_changing_anything(self):
        order = in_state(self.svc, self.ada["id"], [("TEE-1", 1)], "cancelled_draft")
        before = snapshot(self.svc)
        with self.assertRaises(StateError):
            orders.add_line(self.svc, order["id"], "MUG-1", 2)
        self.assertEqual(snapshot(self.svc), before)


if __name__ == "__main__":
    unittest.main()
