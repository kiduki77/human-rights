"""Existing reports and listings that must not change.

Entry points relied on: the ``sales_summary``, ``list_orders``, ``recommend_tiers`` and ``top_products``
commands through ``handlers.handle``.
"""

import unittest

from hidden_tests.support import call, make_service, ok, place, place_and_pay, seed_shop


class ReportRegressionTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_sales_summary_counts_paid_orders_only(self):
        paid = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        place(self.svc, self.bob["id"], [("TEE-1", 1)])
        summary = ok(self.svc, "sales_summary")
        self.assertEqual(
            summary,
            {
                "orders": 1,
                "gross_cents": paid["subtotal_cents"],
                "discount_cents": 0,
                "tax_cents": paid["tax_cents"],
                "shipping_cents": paid["shipping_cents"],
                "net_cents": paid["total_cents"],
                "refunded_cents": 0,
            },
        )

    def test_list_orders_by_customer(self):
        place(self.svc, self.ada["id"], [("MUG-1", 1)])
        place(self.svc, self.bob["id"], [("MUG-1", 1)])
        self.assertEqual([o["customer_id"] for o in ok(self.svc, "list_orders", customer_id=self.bob["id"])], [self.bob["id"]])

    def test_top_products_and_tier_recommendations(self):
        place_and_pay(self.svc, self.ada["id"], [("TEE-1", 12)])
        self.assertEqual(ok(self.svc, "top_products"), [{"sku": "TEE-1", "units": 12}])
        recommendations = ok(self.svc, "recommend_tiers")
        self.assertEqual([(r["customer_id"], r["to"]) for r in recommendations], [(self.ada["id"], "silver")])

    def test_unknown_commands_are_still_rejected(self):
        self.assertEqual(call(self.svc, "customer_report", customer_id=1)["error"]["code"], "invalid")


if __name__ == "__main__":
    unittest.main()
