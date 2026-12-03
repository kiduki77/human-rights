"""Intent t11-raise-prices: raise_prices rounds each new price half up to the cent.

A price rise is money worked out by multiplying, so it follows the same rule as the discount and the tax.
Entry points relied on: the ``raise_prices`` (``bps``) and ``get_product`` commands through
``handlers.handle``, and ``inventory.raise_prices(svc, bps)``.
"""

import unittest

from ordersvc import inventory

from hidden_tests.support import draft, make_service, ok, seed_shop


class RaisePricesRoundingTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def price(self, sku):
        return ok(self.svc, "get_product", sku=sku)["price_cents"]

    def test_three_percent_rise_rounds_half_up(self):
        ok(self.svc, "raise_prices", bps=300)
        self.assertEqual(self.price("MUG-1"), 1288)  # 1250 * 1.03 is 1287.5
        self.assertEqual(self.price("TEE-1"), 2060)
        self.assertEqual(self.price("PEN-1"), 205)  # 199 * 1.03 is 204.97

    def test_one_percent_rise_through_the_service_function(self):
        changed = inventory.raise_prices(self.svc, 100)
        prices = {product["sku"]: product["price_cents"] for product in changed}
        self.assertEqual(prices["MUG-1"], 1263)  # 1262.5
        self.assertEqual(prices["PEN-1"], 201)  # 200.99

    def test_new_orders_use_the_rounded_price(self):
        ok(self.svc, "raise_prices", bps=300)
        order = draft(self.svc, self.ada["id"], [("MUG-1", 2)])
        self.assertEqual(order["subtotal_cents"], 2576)


if __name__ == "__main__":
    unittest.main()
