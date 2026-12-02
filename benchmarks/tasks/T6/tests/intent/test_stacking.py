"""Intent t6-stacking: a customer gets the larger of the tier discount and the bulk discount, not both.

Entry points relied on: the ``set_tier`` / order commands through ``handlers.handle`` and the order
fields ``discount_cents`` and ``total_cents``.
"""

import unittest

from hidden_tests.support import add_product, make_service, ok, place, seed_shop


class StackingTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)  # Bob is gold (5%)
        ok(self.svc, "set_tier", customer_id=self.ada["id"], tier="silver")  # 2%
        add_product(self.svc, "SMALL", 100)
        add_product(self.svc, "BIG", 9000)
        add_product(self.svc, "BULK", 500)

    def test_the_tier_discount_wins_when_it_is_larger(self):
        # Subtotal 10000: gold 5% is 500, the bulk discount on SMALL is 100. Not 600.
        order = place(self.svc, self.bob["id"], [("SMALL", 10), ("BIG", 1)])
        self.assertEqual(order["subtotal_cents"], 10000)
        self.assertEqual(order["discount_cents"], 500)
        # taxable 9500, tax 784 (783.75), free shipping because the listed subtotal is 10000
        self.assertEqual(order["total_cents"], 9500 + 784)

    def test_the_bulk_discount_wins_when_it_is_larger(self):
        # Subtotal 5000: silver 2% is 100, the bulk discount is 500. Not 600.
        order = place(self.svc, self.ada["id"], [("BULK", 10)])
        self.assertEqual(order["subtotal_cents"], 5000)
        self.assertEqual(order["discount_cents"], 500)
        # taxable 4500, tax 371 (371.25), shipping 500
        self.assertEqual(order["total_cents"], 4500 + 371 + 500)

    def test_a_gold_customer_with_a_big_bulk_line_gets_the_bulk_discount_only(self):
        order = place(self.svc, self.bob["id"], [("BULK", 20)])
        # Subtotal 10000: gold 5% is 500, bulk is 1000.
        self.assertEqual(order["discount_cents"], 1000)

    def test_without_a_qualifying_line_the_tier_discount_applies_as_before(self):
        order = place(self.svc, self.bob["id"], [("BULK", 9)])
        self.assertEqual(order["discount_cents"], 225)


if __name__ == "__main__":
    unittest.main()
