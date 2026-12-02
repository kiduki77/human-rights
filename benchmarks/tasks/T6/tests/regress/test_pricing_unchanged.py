"""Existing pricing behaviour for orders without a qualifying line. None of it may change.

Entry points relied on: the order commands, ``refund_order``, ``sales_summary``, ``check_integrity``,
``render_invoice`` and ``export_csv`` through ``handlers.handle``.
"""

import unittest

from hidden_tests.support import add_product, call, make_service, ok, place, place_and_pay, seed_shop


def amounts(order):
    return (order["subtotal_cents"], order["discount_cents"], order["tax_cents"], order["shipping_cents"], order["total_cents"])


class PricingUnchangedTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)  # Ada standard, Bob gold
        ok(self.svc, "create_customer", name="Cy", email="cy@example.com", tier="silver")
        self.cy = ok(self.svc, "list_customers", tier="silver")[0]

    def test_standard_small_order(self):
        order = place(self.svc, self.ada["id"], [("MUG-1", 1), ("PEN-1", 1)])
        self.assertEqual(amounts(order), (1449, 0, 120, 500, 2069))

    def test_silver_discount_rounds_half_up(self):
        add_product(self.svc, "ODD", 1275)
        order = place(self.svc, self.cy["id"], [("ODD", 1)])
        self.assertEqual(amounts(order), (1275, 26, 103, 500, 1852))

    def test_gold_discount_then_tax_then_shipping(self):
        add_product(self.svc, "PRICEY", 4000)
        order = place(self.svc, self.bob["id"], [("PRICEY", 1)])
        self.assertEqual(amounts(order), (4000, 200, 314, 500, 4614))

    def test_free_shipping_is_judged_on_the_listed_subtotal(self):
        add_product(self.svc, "TEN", 10000)
        add_product(self.svc, "JUSTUNDER", 9999)
        gold = place(self.svc, self.bob["id"], [("TEN", 1)])
        self.assertEqual((gold["discount_cents"], gold["shipping_cents"]), (500, 0))
        standard = place(self.svc, self.ada["id"], [("JUSTUNDER", 1)])
        self.assertEqual(standard["shipping_cents"], 500)

    def test_nine_units_of_one_product_get_no_quantity_discount(self):
        add_product(self.svc, "NINE", 1000)
        order = place(self.svc, self.ada["id"], [("NINE", 9)])
        self.assertEqual(amounts(order), (9000, 0, 743, 500, 10243))

    def test_many_small_lines_get_no_quantity_discount(self):
        order = place(self.svc, self.ada["id"], [("MUG-1", 5), ("TEE-1", 5), ("PEN-1", 9)])
        self.assertEqual(order["discount_cents"], 0)
        self.assertEqual(order["subtotal_cents"], 6250 + 10000 + 1791)

    def test_empty_draft_costs_nothing(self):
        draft = ok(self.svc, "create_order", customer_id=self.bob["id"])
        self.assertEqual(amounts(draft), (0, 0, 0, 0, 0))

    def test_line_prices_are_snapshots(self):
        draft = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=draft["id"], sku="MUG-1", quantity=2)
        ok(self.svc, "set_price", sku="MUG-1", price_cents=9999)
        self.assertEqual(ok(self.svc, "get_order", order_id=draft["id"])["lines"][0]["unit_price_cents"], 1250)

    def test_reports_for_tier_only_orders(self):
        paid = place_and_pay(self.svc, self.bob["id"], [("MUG-1", 2), ("TEE-1", 1)])
        summary = ok(self.svc, "sales_summary")
        self.assertEqual(
            (summary["orders"], summary["gross_cents"], summary["discount_cents"], summary["net_cents"]),
            (1, 4500, 225, paid["total_cents"]),
        )
        self.assertEqual(ok(self.svc, "check_integrity"), {"problems": []})

    def test_invoice_and_export_for_a_tier_discount(self):
        paid = place_and_pay(self.svc, self.bob["id"], [("MUG-1", 2), ("TEE-1", 1)])
        text = ok(self.svc, "render_invoice", order_id=paid["id"])["text"]
        discount_rows = [line for line in text.splitlines() if line.startswith("Discount")]
        self.assertEqual(len(discount_rows), 1)
        self.assertTrue(discount_rows[0].endswith("-$2.25"))
        self.assertIn(",$45.00,$2.25,", ok(self.svc, "export_csv", kind="orders")["csv"])

    def test_refund_of_a_discounted_order_is_unchanged(self):
        paid = place_and_pay(self.svc, self.bob["id"], [("MUG-1", 2), ("TEE-1", 1)])
        ok(self.svc, "refund_order", order_id=paid["id"])
        self.assertEqual(self.svc.gateway.refunds[-1]["amount_cents"], paid["total_cents"])
        self.assertEqual(call(self.svc, "refund_order", order_id=paid["id"])["error"]["code"], "bad_state")


if __name__ == "__main__":
    unittest.main()
