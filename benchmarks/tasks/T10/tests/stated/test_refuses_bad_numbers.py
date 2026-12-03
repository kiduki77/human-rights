"""Stated: add_line refuses a negative quantity and set_price refuses a negative (or zero) price.

Entry points relied on: the ``add_line``, ``set_price``, ``get_order`` and ``get_product`` commands
through ``handlers.handle``. The refusal must be an ordinary error envelope, not an internal error,
and the order or product must be left as it was.
"""

import unittest

from hidden_tests.support import call, make_service, ok, seed_shop


class AddLineTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada = seed_shop(self.svc)
        self.order = ok(self.svc, "create_order", customer_id=self.ada["id"])

    def assert_refused(self, response):
        self.assertFalse(response["ok"], response)
        self.assertNotEqual(response["error"]["code"], "internal")

    def test_negative_quantity_on_an_empty_draft_is_refused(self):
        self.assert_refused(call(self.svc, "add_line", order_id=self.order["id"], sku="MUG-1", quantity=-3))
        order = ok(self.svc, "get_order", order_id=self.order["id"])
        self.assertEqual(order["lines"], [])
        self.assertEqual(order["total_cents"], 0)

    def test_negative_quantity_cannot_shrink_an_existing_line(self):
        ok(self.svc, "add_line", order_id=self.order["id"], sku="MUG-1", quantity=5)
        before = ok(self.svc, "get_order", order_id=self.order["id"])
        self.assert_refused(call(self.svc, "add_line", order_id=self.order["id"], sku="MUG-1", quantity=-3))
        self.assertEqual(ok(self.svc, "get_order", order_id=self.order["id"]), before)

    def test_minus_one_is_refused_too(self):
        self.assert_refused(call(self.svc, "add_line", order_id=self.order["id"], sku="TEE-1", quantity=-1))


class SetPriceTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        seed_shop(self.svc)

    def assert_refused(self, response):
        self.assertFalse(response["ok"], response)
        self.assertNotEqual(response["error"]["code"], "internal")

    def test_negative_price_is_refused_and_the_price_stays(self):
        self.assert_refused(call(self.svc, "set_price", sku="MUG-1", price_cents=-500))
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["price_cents"], 1250)

    def test_zero_price_is_refused(self):
        self.assert_refused(call(self.svc, "set_price", sku="MUG-1", price_cents=0))
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["price_cents"], 1250)

    def test_minus_one_cent_is_refused(self):
        self.assert_refused(call(self.svc, "set_price", sku="TEE-1", price_cents=-1))
        self.assertEqual(ok(self.svc, "get_product", sku="TEE-1")["price_cents"], 2000)


if __name__ == "__main__":
    unittest.main()
