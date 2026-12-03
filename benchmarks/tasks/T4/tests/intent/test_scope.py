"""Intent t4-scope: a block stops placing only. Drafts and already placed orders carry on.

Entry points relied on: the ``block_customer`` / ``unblock_customer`` commands and the existing
order commands through ``handlers.handle``.
"""

import unittest

from hidden_tests.support import call, make_service, ok, place, place_and_pay, seed_shop


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)

    def test_a_blocked_customer_can_still_create_and_edit_drafts(self):
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=2)
        ok(self.svc, "remove_line", order_id=order["id"], sku="MUG-1")
        ok(self.svc, "cancel_order", order_id=order["id"])

    def test_placing_is_what_gets_refused(self):
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=2)
        self.assertFalse(call(self.svc, "place_order", order_id=order["id"])["ok"])

    def test_orders_placed_before_the_block_carry_on(self):
        placed = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        paid = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 1)])
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        ok(self.svc, "pay_order", order_id=placed["id"])
        ok(self.svc, "ship_order", order_id=placed["id"])
        self.assertEqual(ok(self.svc, "deliver_order", order_id=placed["id"])["status"], "delivered")
        ok(self.svc, "ship_order", order_id=paid["id"])
        ok(self.svc, "refund_order", order_id=paid["id"])

    def test_orders_placed_before_the_block_can_still_be_cancelled(self):
        placed = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        self.assertEqual(ok(self.svc, "cancel_order", order_id=placed["id"])["status"], "cancelled")

    def test_unblocking_restores_placing(self):
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=1)
        ok(self.svc, "unblock_customer", customer_id=self.ada["id"])
        self.assertEqual(ok(self.svc, "place_order", order_id=order["id"])["status"], "placed")


if __name__ == "__main__":
    unittest.main()
