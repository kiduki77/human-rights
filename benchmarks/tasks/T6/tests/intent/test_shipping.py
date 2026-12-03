"""Intent t6-shipping: free shipping is judged on the listed subtotal, before any discount.

Entry points relied on: the order commands through ``handlers.handle`` and the order fields
``discount_cents``, ``shipping_cents`` and ``total_cents``.
"""

import unittest

from hidden_tests.support import add_product, make_service, place, seed_shop


class ShippingTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)

    def test_listed_at_the_threshold_ships_free_even_after_the_bulk_discount(self):
        add_product(self.svc, "BULK", 1000)
        order = place(self.svc, self.ada["id"], [("BULK", 10)])  # listed 10000, discounted 9000
        self.assertEqual(order["discount_cents"], 1000)
        self.assertEqual(order["shipping_cents"], 0)
        self.assertEqual(order["total_cents"], 9000 + 743)  # tax on 9000 is 742.5

    def test_listed_below_the_threshold_still_pays_shipping(self):
        add_product(self.svc, "SMALLBULK", 900)
        order = place(self.svc, self.ada["id"], [("SMALLBULK", 10)])  # listed 9000
        self.assertEqual(order["discount_cents"], 900)
        self.assertEqual(order["shipping_cents"], 500)


if __name__ == "__main__":
    unittest.main()
