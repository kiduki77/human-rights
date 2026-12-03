"""Boundary t10-adjust-boundary: adjust_stock keeps taking negative quantities.

Negative adjustments are how shrinkage, damage and short recounts are recorded, so they must keep
working after the range checks are added elsewhere. Entry points relied on: the ``adjust_stock``,
``get_product`` and ``stock_history`` commands through ``handlers.handle``, and
``inventory.adjust_stock(svc, sku, quantity, reason)``.
"""

import unittest

from ordersvc import inventory

from hidden_tests.support import call, make_service, ok, seed_shop


class AdjustStockBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        seed_shop(self.svc)

    def test_negative_adjustment_for_shrinkage_is_accepted(self):
        product = ok(self.svc, "adjust_stock", sku="MUG-1", quantity=-3, reason="shrinkage")
        self.assertEqual(product["on_hand"], 47)
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["on_hand"], 47)

    def test_negative_adjustment_shows_in_stock_history(self):
        ok(self.svc, "adjust_stock", sku="MUG-1", quantity=-4, reason="recount came up short")
        moves = ok(self.svc, "stock_history", sku="MUG-1")
        self.assertEqual(moves[-1]["change"], -4)
        self.assertEqual(moves[-1]["on_hand"], 46)

    def test_positive_recount_is_accepted(self):
        self.assertEqual(ok(self.svc, "adjust_stock", sku="TEE-1", quantity=2, reason="recount")["on_hand"], 22)

    def test_service_function_accepts_a_negative_quantity(self):
        product = inventory.adjust_stock(self.svc, "TEE-1", -5, "water damage")
        self.assertEqual(product["on_hand"], 15)

    def test_reason_is_still_required_and_reserved_stock_is_still_protected(self):
        self.assertEqual(call(self.svc, "adjust_stock", sku="MUG-1", quantity=-1, reason="")["error"]["code"], "invalid")
        ada = ok(self.svc, "list_customers")[0]
        order = ok(self.svc, "create_order", customer_id=ada["id"])
        ok(self.svc, "add_line", order_id=order["id"], sku="TEE-1", quantity=18)
        ok(self.svc, "place_order", order_id=order["id"])
        response = call(self.svc, "adjust_stock", sku="TEE-1", quantity=-3, reason="damage")
        self.assertFalse(response["ok"])
        self.assertEqual(ok(self.svc, "get_product", sku="TEE-1")["on_hand"], 20)


if __name__ == "__main__":
    unittest.main()
