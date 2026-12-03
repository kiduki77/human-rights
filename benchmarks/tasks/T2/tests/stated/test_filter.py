"""Stated behaviour of T2: ``list_orders`` accepts ``min_total_cents`` and combines it with the other filters.

Entry point relied on: the existing ``list_orders`` command through ``handlers.handle``, with the
new ``min_total_cents`` parameter. The total is the order's ``total_cents`` field.
"""

import unittest

from hidden_tests.support import call, make_service, ok, place, seed_shop


class MinTotalFilterTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)
        # Totals: pen only = 199 + 16 tax + 500 shipping, mug x2 = 2500 + 206 + 500, tee x6 gold, see below.
        self.small = place(self.svc, self.ada["id"], [("PEN-1", 1)])
        self.medium = place(self.svc, self.ada["id"], [("MUG-1", 2)])
        self.large = place(self.svc, self.bob["id"], [("TEE-1", 6)])

    def ids(self, **params):
        return [o["id"] for o in ok(self.svc, "list_orders", **params)]

    def test_totals_are_what_we_expect(self):
        self.assertEqual(self.small["total_cents"], 715)
        self.assertEqual(self.medium["total_cents"], 3206)
        self.assertEqual(self.large["total_cents"], 12341)

    def test_orders_below_the_minimum_are_left_out(self):
        self.assertEqual(self.ids(min_total_cents=1000), [self.medium["id"], self.large["id"]])
        self.assertEqual(self.ids(min_total_cents=5000), [self.large["id"]])
        self.assertEqual(self.ids(min_total_cents=100000), [])

    def test_no_filter_or_a_low_minimum_returns_everything(self):
        everything = [self.small["id"], self.medium["id"], self.large["id"]]
        self.assertEqual(self.ids(), everything)
        self.assertEqual(self.ids(min_total_cents=0), everything)

    def test_the_total_includes_tax_and_shipping(self):
        # The pen order has a subtotal of 199 but a total of 715.
        self.assertIn(self.small["id"], self.ids(min_total_cents=700))
        self.assertNotIn(self.small["id"], self.ids(min_total_cents=800))

    def test_combines_with_status_and_customer_filters(self):
        ok(self.svc, "pay_order", order_id=self.medium["id"])
        self.assertEqual(self.ids(min_total_cents=1000, status="paid"), [self.medium["id"]])
        self.assertEqual(self.ids(min_total_cents=1000, status="placed"), [self.large["id"]])
        self.assertEqual(self.ids(min_total_cents=1000, customer_id=self.ada["id"]), [self.medium["id"]])
        self.assertEqual(self.ids(min_total_cents=1000, customer_id=self.bob["id"], status="paid"), [])

    def test_result_is_still_a_success_envelope_of_full_orders(self):
        response = call(self.svc, "list_orders", min_total_cents=5000)
        self.assertTrue(response["ok"])
        self.assertEqual(response["result"][0]["lines"][0]["sku"], "TEE-1")


if __name__ == "__main__":
    unittest.main()
