"""Intent t6-reports: the bulk discount is part of the order's discount everywhere it is reported.

Entry points relied on: the ``sales_summary``, ``check_integrity``, ``render_invoice`` and
``export_csv`` commands through ``handlers.handle`` and the order field ``discount_cents``.
"""

import unittest

from hidden_tests.support import add_product, make_service, ok, place_and_pay, seed_shop


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)
        add_product(self.svc, "BULK", 500)
        self.order = place_and_pay(self.svc, self.ada["id"], [("BULK", 10)])

    def test_the_order_discount_is_the_bulk_discount(self):
        self.assertEqual(self.order["discount_cents"], 500)

    def test_the_sales_summary_counts_it(self):
        summary = ok(self.svc, "sales_summary")
        self.assertEqual(summary["gross_cents"], 5000)
        self.assertEqual(summary["discount_cents"], 500)
        self.assertEqual(summary["net_cents"], self.order["total_cents"])

    def test_the_integrity_check_finds_nothing_wrong(self):
        self.assertEqual(ok(self.svc, "check_integrity"), {"problems": []})

    def test_the_invoice_shows_it_in_the_discount_row(self):
        text = ok(self.svc, "render_invoice", order_id=self.order["id"])["text"]
        discount_rows = [line for line in text.splitlines() if line.startswith("Discount")]
        self.assertEqual(len(discount_rows), 1)
        self.assertTrue(discount_rows[0].endswith("-$5.00"), discount_rows[0])

    def test_the_orders_export_lists_it(self):
        csv_text = ok(self.svc, "export_csv", kind="orders")["csv"]
        self.assertIn(",$50.00,$5.00,", csv_text)  # subtotal then discount


if __name__ == "__main__":
    unittest.main()
