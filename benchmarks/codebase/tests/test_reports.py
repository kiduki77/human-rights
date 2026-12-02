import unittest

from ordersvc import orders, refunds, reports

from tests.support import make_service, ok, place, place_and_pay, seed_shop


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_empty_summary(self):
        summary = reports.sales_summary(self.svc)
        self.assertEqual(summary["orders"], 0)
        self.assertEqual(summary["net_cents"], 0)

    def test_summary_counts_paid_shipped_and_delivered_only(self):
        paid = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        shipped = place_and_pay(self.svc, self.bob["id"], [("TEE-1", 1)])
        orders.ship_order(self.svc, shipped["id"])
        place(self.svc, self.ada["id"], [("PEN-1", 1)])  # placed, not paid
        refunded = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        refunds.refund_order(self.svc, refunded["id"])
        summary = reports.sales_summary(self.svc)
        self.assertEqual(summary["orders"], 2)
        self.assertEqual(summary["net_cents"], paid["total_cents"] + shipped["total_cents"])
        self.assertEqual(summary["discount_cents"], paid["discount_cents"] + shipped["discount_cents"])
        self.assertEqual(summary["refunded_cents"], refunded["total_cents"])

    def test_since_filters_on_payment_time(self):
        place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.svc.clock.advance(1000)
        cutoff = self.svc.now()
        place_and_pay(self.svc, self.ada["id"], [("TEE-1", 1)])
        self.assertEqual(reports.sales_summary(self.svc, since=cutoff)["orders"], 1)

    def test_low_stock_report(self):
        ok(self.svc, "create_product", sku="RARE", name="Rare thing", price_cents=500, on_hand=2)
        rows = reports.low_stock_report(self.svc, threshold=3)
        self.assertEqual(rows, [{"sku": "RARE", "name": "Rare thing", "available": 2}])

    def test_customer_totals_match_summary_rule(self):
        place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        place(self.svc, self.ada["id"], [("MUG-1", 1)])
        totals = reports.customer_totals(self.svc)
        self.assertEqual(totals[self.ada["id"]]["orders"], 1)


if __name__ == "__main__":
    unittest.main()
