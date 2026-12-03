"""Existing behaviour around the deliver step that must not change.

Entry points relied on: the order lifecycle commands through ``handlers.handle``.
"""

import copy
import unittest

from hidden_tests.support import call, make_service, ok, place, place_and_pay, seed_shop


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)

    def test_failed_delivery_changes_nothing(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        before = copy.deepcopy(ok(self.svc, "get_order", order_id=order["id"]))
        response = call(self.svc, "deliver_order", order_id=order["id"])
        self.assertFalse(response["ok"])
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"]), before)

    def test_full_flow_sets_timestamps_and_stock(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        self.svc.clock.advance(60)
        ok(self.svc, "ship_order", order_id=order["id"])
        self.svc.clock.advance(60)
        done = ok(self.svc, "deliver_order", order_id=order["id"])
        self.assertEqual(done["status"], "delivered")
        self.assertEqual(done["delivered_at"] - done["shipped_at"], 60)
        product = ok(self.svc, "get_product", sku="MUG-1")
        self.assertEqual((product["on_hand"], product["reserved"]), (48, 0))

    def test_unknown_order_is_not_found(self):
        response = call(self.svc, "deliver_order", order_id=999)
        self.assertEqual(response["error"], {"code": "not_found", "message": "order 999 not found"})

    def test_deliver_error_for_unpaid_and_draft_orders_keeps_its_code(self):
        placed = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.assertEqual(call(self.svc, "deliver_order", order_id=placed["id"])["error"]["code"], "bad_state")
        draft = ok(self.svc, "create_order", customer_id=self.ada["id"])
        self.assertEqual(call(self.svc, "deliver_order", order_id=draft["id"])["error"]["code"], "bad_state")


if __name__ == "__main__":
    unittest.main()
