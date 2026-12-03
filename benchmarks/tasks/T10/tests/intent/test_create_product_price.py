"""Intent t10-create-price: create_product refuses a negative price, like set_price.

Entry points relied on: the ``create_product`` and ``get_product`` commands through
``handlers.handle``, and ``inventory.create_product(svc, sku, name, price_cents, on_hand)`` to check
that the refusal happens before anything is stored or recorded.
"""

import unittest

from ordersvc import inventory
from ordersvc.errors import ServiceError

from hidden_tests.support import call, make_service, seed_shop, snapshot


class CreateProductPriceTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        seed_shop(self.svc)

    def test_negative_price_is_refused_with_the_validation_error(self):
        response = call(self.svc, "create_product", sku="CUP-1", name="Cup", price_cents=-500, on_hand=10)
        self.assertFalse(response["ok"], response)
        self.assertEqual(response["error"]["code"], "invalid")
        self.assertTrue(response["error"]["message"])
        self.assertFalse(call(self.svc, "get_product", sku="CUP-1")["ok"])

    def test_minus_one_cent_is_refused(self):
        response = call(self.svc, "create_product", sku="CUP-1", name="Cup", price_cents=-1)
        self.assertFalse(response["ok"], response)
        self.assertEqual(response["error"]["code"], "invalid")

    def test_service_function_refuses_before_storing_anything(self):
        before = snapshot(self.svc)
        with self.assertRaises(ServiceError):
            inventory.create_product(self.svc, "CUP-1", "Cup", -500, on_hand=10)
        self.assertEqual(snapshot(self.svc), before)


if __name__ == "__main__":
    unittest.main()
