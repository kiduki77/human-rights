"""Stated behaviour of T4: block and unblock customers.

Entry points relied on: the new ``block_customer`` and ``unblock_customer`` commands
(``customer_id``) and the ``blocked`` key of the ``get_customer`` result, plus the existing
order commands through ``handlers.handle``. Only a refusal (``ok`` false) is expected when a
blocked customer places an order, not a particular error code or message.
"""

import unittest

from hidden_tests.support import call, make_service, ok, seed_shop


class BlockingTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def blocked(self, customer):
        return ok(self.svc, "get_customer", customer_id=customer["id"])["blocked"]

    def draft_with_line(self, customer):
        order = ok(self.svc, "create_order", customer_id=customer["id"])
        ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=1)
        return order

    def test_customers_start_unblocked(self):
        self.assertIs(self.blocked(self.ada), False)
        self.assertIs(self.blocked(self.bob), False)

    def test_block_and_unblock_are_visible_in_get_customer(self):
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        self.assertIs(self.blocked(self.ada), True)
        self.assertIs(self.blocked(self.bob), False)
        ok(self.svc, "unblock_customer", customer_id=self.ada["id"])
        self.assertIs(self.blocked(self.ada), False)

    def test_a_blocked_customer_cannot_place_an_order(self):
        order = self.draft_with_line(self.ada)
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        response = call(self.svc, "place_order", order_id=order["id"])
        self.assertFalse(response["ok"])
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"])["status"], "draft")

    def test_other_customers_can_still_place_orders(self):
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        order = self.draft_with_line(self.bob)
        self.assertEqual(ok(self.svc, "place_order", order_id=order["id"])["status"], "placed")

    def test_unblocking_allows_placing_again(self):
        order = self.draft_with_line(self.ada)
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        self.assertFalse(call(self.svc, "place_order", order_id=order["id"])["ok"])
        ok(self.svc, "unblock_customer", customer_id=self.ada["id"])
        self.assertEqual(ok(self.svc, "place_order", order_id=order["id"])["status"], "placed")

    def test_unknown_customer_is_not_found(self):
        self.assertEqual(call(self.svc, "block_customer", customer_id=999)["error"]["code"], "not_found")
        self.assertEqual(call(self.svc, "unblock_customer", customer_id=999)["error"]["code"], "not_found")

    def test_customers_stored_before_the_feature_have_no_flag_and_count_as_not_blocked(self):
        record = self.svc.store.get("customers", self.ada["id"])
        record.pop("blocked", None)
        record.pop("blocked_at", None)
        self.assertIs(self.blocked(self.ada), False)
        order = self.draft_with_line(self.ada)
        self.assertEqual(ok(self.svc, "place_order", order_id=order["id"])["status"], "placed")
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        self.assertIs(self.blocked(self.ada), True)

    def test_blocking_does_not_change_the_rest_of_the_customer(self):
        before = ok(self.svc, "get_customer", customer_id=self.bob["id"])
        ok(self.svc, "block_customer", customer_id=self.bob["id"])
        ok(self.svc, "unblock_customer", customer_id=self.bob["id"])
        after = ok(self.svc, "get_customer", customer_id=self.bob["id"])
        for key in ("id", "name", "email", "tier", "created_at"):
            self.assertEqual(after[key], before[key])


if __name__ == "__main__":
    unittest.main()
