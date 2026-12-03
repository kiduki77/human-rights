"""Intent t12-remove-line: remove_line, like add_line, changes lines only on a draft.

Once an order is placed its lines are what was reserved, priced and possibly paid for; on a cancelled
or refunded order they are the record of what it was. remove_line on any order that is not a draft is
refused with the service's normal state error (code bad_state), before the lines, totals, stock or
audit trail change. Entry points relied on: the order commands through ``handlers.handle``,
``orders.remove_line`` called directly, and ``audit_log``.
"""

import unittest

from ordersvc import orders
from ordersvc.errors import StateError

from hidden_tests.support import assert_state_refusal, call, in_state, make_service, ok, seed_shop, snapshot


class RemoveLineStateTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada = seed_shop(self.svc)

    def assert_remove_refused(self, status):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2), ("TEE-1", 1)], status)
        before = snapshot(self.svc)
        events = len(ok(self.svc, "audit_log", entity="order", entity_id=order["id"]))
        assert_state_refusal(self, call(self.svc, "remove_line", order_id=order["id"], sku="TEE-1"))
        after = ok(self.svc, "get_order", order_id=order["id"])
        self.assertEqual([line["sku"] for line in after["lines"]], ["MUG-1", "TEE-1"])
        self.assertEqual(after["total_cents"], order["total_cents"])
        self.assertEqual(len(ok(self.svc, "audit_log", entity="order", entity_id=order["id"])), events)
        self.assertEqual(snapshot(self.svc), before)

    def test_placed_order_keeps_its_lines(self):
        self.assert_remove_refused("placed")

    def test_paid_order_keeps_its_lines(self):
        self.assert_remove_refused("paid")

    def test_cancelled_order_keeps_its_lines(self):
        self.assert_remove_refused("cancelled")

    def test_cancelled_draft_keeps_its_lines(self):
        self.assert_remove_refused("cancelled_draft")

    def test_shipped_and_refunded_orders_keep_their_lines(self):
        self.assert_remove_refused("shipped")
        self.assert_remove_refused("refunded")

    def test_service_function_refuses_before_changing_anything(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2), ("TEE-1", 1)], "placed")
        before = snapshot(self.svc)
        with self.assertRaises(StateError):
            orders.remove_line(self.svc, order["id"], "TEE-1")
        self.assertEqual(snapshot(self.svc), before)


if __name__ == "__main__":
    unittest.main()
