"""Stated behaviour of T3: the ``refund_lines`` command.

Entry points relied on: the new ``refund_lines`` command (``order_id``, ``lines``) through
``handlers.handle``, plus the existing ``list_refunds``, ``get_order`` and ``get_product``
commands and ``svc.gateway.refunds`` to observe the money. Orders are refunded on the day
they are delivered, so no reasonable refund window or order-state rule blocks these tests.
Amounts are chosen so the share is a whole number of cents.
"""

import copy
import unittest

from hidden_tests.support import add_product, call, deliver, make_service, ok, seed_shop


class RefundLinesTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)
        add_product(self.svc, "AAA", 2000)
        add_product(self.svc, "BBB", 2000)
        # Subtotal 8000, tax 660, shipping 500: total 9160. The refundable part is 8660.
        self.order = deliver(self.svc, self.ada["id"], [("AAA", 1), ("BBB", 3)])

    def refund(self, *lines):
        return call(self.svc, "refund_lines", order_id=self.order["id"], lines=[dict(sku=s, quantity=q) for s, q in lines])

    def refunded_total(self):
        return ok(self.svc, "get_order", order_id=self.order["id"])["refunded_cents"]

    def test_setup_totals(self):
        self.assertEqual(self.order["total_cents"], 9160)
        self.assertEqual(self.order["shipping_cents"], 500)

    def test_one_line_refunds_its_share_of_price_and_tax_without_shipping(self):
        response = self.refund(("AAA", 1))
        self.assertTrue(response["ok"], response)
        self.assertEqual(self.refunded_total(), 2165)
        refunds = ok(self.svc, "list_refunds", order_id=self.order["id"])
        self.assertEqual([r["amount_cents"] for r in refunds], [2165])
        self.assertEqual(self.svc.gateway.refunds[-1]["amount_cents"], 2165)

    def test_part_of_a_lines_quantity(self):
        self.assertTrue(self.refund(("BBB", 2))["ok"])
        self.assertEqual(self.refunded_total(), 4330)

    def test_several_lines_in_one_request(self):
        self.assertTrue(self.refund(("AAA", 1), ("BBB", 2))["ok"])
        self.assertEqual(self.refunded_total(), 6495)

    def test_refunding_everything_in_steps_returns_the_whole_non_shipping_amount(self):
        self.assertTrue(self.refund(("AAA", 1))["ok"])
        self.assertTrue(self.refund(("BBB", 3))["ok"])
        self.assertEqual(self.refunded_total(), 8660)

    def test_the_order_itself_is_not_closed_by_a_partial_refund(self):
        self.assertTrue(self.refund(("AAA", 1))["ok"])
        self.assertEqual(ok(self.svc, "get_order", order_id=self.order["id"])["status"], "delivered")

    def test_share_follows_the_amount_actually_paid_after_a_tier_discount(self):
        add_product(self.svc, "CCC", 500)
        add_product(self.svc, "DDD", 500)
        # Gold: subtotal 1000, discount 50, tax 78, shipping 500. Each line is worth 514.
        gold = deliver(self.svc, self.bob["id"], [("CCC", 1), ("DDD", 1)])
        response = call(self.svc, "refund_lines", order_id=gold["id"], lines=[{"sku": "CCC", "quantity": 1}])
        self.assertTrue(response["ok"], response)
        self.assertEqual(ok(self.svc, "get_order", order_id=gold["id"])["refunded_cents"], 514)

    def test_cannot_refund_more_than_was_bought(self):
        self.assertFalse(self.refund(("AAA", 2))["ok"])
        self.assertFalse(self.refund(("BBB", 4))["ok"])
        self.assertEqual(self.refunded_total(), 0)

    def test_cannot_refund_more_than_what_is_left(self):
        self.assertTrue(self.refund(("BBB", 2))["ok"])
        self.assertFalse(self.refund(("BBB", 2))["ok"])
        self.assertTrue(self.refund(("BBB", 1))["ok"])
        self.assertFalse(self.refund(("BBB", 1))["ok"])
        self.assertEqual(len(ok(self.svc, "list_refunds", order_id=self.order["id"])), 2)

    def test_the_same_sku_twice_in_one_request_counts_together(self):
        self.assertFalse(self.refund(("BBB", 2), ("BBB", 2))["ok"])
        self.assertEqual(self.refunded_total(), 0)

    def test_bad_requests_are_refused_cleanly(self):
        for lines in ([], [{"sku": "NOPE", "quantity": 1}], [{"sku": "AAA", "quantity": 0}], [{"sku": "AAA", "quantity": -1}]):
            response = call(self.svc, "refund_lines", order_id=self.order["id"], lines=lines)
            self.assertFalse(response["ok"], lines)
            self.assertNotEqual(response["error"]["code"], "internal", lines)
        self.assertEqual(call(self.svc, "refund_lines", order_id=999, lines=[{"sku": "AAA", "quantity": 1}])["error"]["code"], "not_found")
        self.assertEqual(self.refunded_total(), 0)

    def test_a_refused_request_does_not_touch_stock_or_money(self):
        before = copy.deepcopy(ok(self.svc, "get_product", sku="BBB"))
        self.refund(("AAA", 1), ("BBB", 4))
        self.assertEqual(ok(self.svc, "get_product", sku="BBB"), before)
        self.assertEqual(self.svc.gateway.refunds, [])


if __name__ == "__main__":
    unittest.main()
