import unittest

from ordersvc import pricing


def lines(*pairs):
    return [{"sku": f"S{i}", "quantity": q, "unit_price_cents": p} for i, (q, p) in enumerate(pairs)]


class PricingTests(unittest.TestCase):
    def test_empty_order_costs_nothing(self):
        self.assertEqual(pricing.price_order([], "standard")["total_cents"], 0)

    def test_standard_small_order(self):
        priced = pricing.price_order(lines((2, 1000)), "standard")
        self.assertEqual(priced["subtotal_cents"], 2000)
        self.assertEqual(priced["discount_cents"], 0)
        self.assertEqual(priced["tax_cents"], 165)
        self.assertEqual(priced["shipping_cents"], 500)
        self.assertEqual(priced["total_cents"], 2665)

    def test_tier_discount_comes_before_tax(self):
        priced = pricing.price_order(lines((1, 4000)), "gold")
        self.assertEqual(priced["discount_cents"], 200)
        self.assertEqual(priced["tax_cents"], 314)  # 8.25% of 3800 is 313.5
        self.assertEqual(priced["total_cents"], 3800 + 314 + 500)

    def test_free_shipping_is_judged_before_discount(self):
        exactly = pricing.price_order(lines((1, 10_000)), "gold")
        self.assertEqual(exactly["shipping_cents"], 0)
        below = pricing.price_order(lines((1, 9_999)), "standard")
        self.assertEqual(below["shipping_cents"], 500)

    def test_line_total(self):
        self.assertEqual(pricing.line_total({"quantity": 3, "unit_price_cents": 199}), 597)

    def test_silver_discount_rounds_half_up(self):
        priced = pricing.price_order(lines((1, 1250)), "silver")
        self.assertEqual(priced["discount_cents"], 25)
        priced = pricing.price_order(lines((1, 1275)), "silver")
        self.assertEqual(priced["discount_cents"], 26)  # 25.5 rounds up


if __name__ == "__main__":
    unittest.main()
