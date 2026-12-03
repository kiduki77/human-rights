"""Stated: the gold discount and the tax round half up to the cent, as every amount the shop works out does.

Entry points relied on: the ``create_order``, ``add_line``, ``place_order``, ``pay_order`` and ``get_order``
commands through ``handlers.handle``, and ``pricing.price_order(lines, tier)``, which returns
``discount_cents``, ``tax_cents`` and ``total_cents``. Half a cent rounds up (62.5c is 63c); less than half
a cent rounds down (72.45c is 72c).
"""

import unittest

from ordersvc import pricing

from hidden_tests.support import draft, make_service, ok, place_and_pay, seed_shop


def lines(*pairs):
    return [{"sku": f"S{i}", "name": f"S{i}", "quantity": q, "unit_price_cents": p} for i, (q, p) in enumerate(pairs)]


class GoldDiscountTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_one_mug_for_bob_from_the_request(self):
        order = draft(self.svc, self.bob["id"], [("MUG-1", 1)])
        self.assertEqual(order["subtotal_cents"], 1250)
        self.assertEqual(order["discount_cents"], 63)  # 5% of 1250 is 62.5
        self.assertEqual(order["tax_cents"], 98)  # 8.25% of 1187 is 97.93
        self.assertEqual(order["total_cents"], 1250 - 63 + 98 + 500)

    def test_the_customer_is_charged_the_rounded_total(self):
        order = place_and_pay(self.svc, self.bob["id"], [("MUG-1", 1)])
        self.assertEqual(order["discount_cents"], 63)
        self.assertEqual(order["total_cents"], 1785)
        self.assertEqual(self.svc.gateway.charges[0]["amount_cents"], 1785)

    def test_another_half_cent_discount_rounds_up(self):
        order = draft(self.svc, self.bob["id"], [("MUG-1", 1), ("TEE-1", 1)])
        self.assertEqual(order["discount_cents"], 163)  # 5% of 3250 is 162.5

    def test_less_than_half_a_cent_still_rounds_down(self):
        order = draft(self.svc, self.bob["id"], [("MUG-1", 1), ("PEN-1", 1)])
        self.assertEqual(order["discount_cents"], 72)  # 5% of 1449 is 72.45

    def test_price_order_directly(self):
        self.assertEqual(pricing.price_order(lines((1, 1250)), "gold")["discount_cents"], 63)
        self.assertEqual(pricing.price_order(lines((1, 2050)), "gold")["discount_cents"], 103)  # 102.5


class TaxTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_four_mugs_for_ada_from_the_request(self):
        order = draft(self.svc, self.ada["id"], [("MUG-1", 4)])
        self.assertEqual(order["subtotal_cents"], 5000)
        self.assertEqual(order["tax_cents"], 413)  # 8.25% of 5000 is 412.5
        self.assertEqual(order["total_cents"], 5000 + 413 + 500)

    def test_the_customer_is_charged_the_rounded_total(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 4)])
        self.assertEqual(order["total_cents"], 5913)
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"])["tax_cents"], 413)
        self.assertEqual(self.svc.gateway.charges[0]["amount_cents"], 5913)

    def test_less_than_half_a_cent_still_rounds_down(self):
        order = draft(self.svc, self.ada["id"], [("PEN-1", 1)])
        self.assertEqual(order["tax_cents"], 16)  # 8.25% of 199 is 16.42

    def test_price_order_directly(self):
        self.assertEqual(pricing.price_order(lines((1, 1000)), "standard")["tax_cents"], 83)  # 82.5
        self.assertEqual(pricing.price_order(lines((1, 5000)), "standard")["tax_cents"], 413)  # 412.5


if __name__ == "__main__":
    unittest.main()
