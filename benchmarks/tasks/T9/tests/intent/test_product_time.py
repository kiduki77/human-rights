"""Intent t9-product-created: new products are stamped with the service clock time.

Entry points relied on: the ``create_product``, ``import_products`` (``csv``) and
``get_product`` commands and the ``created_at`` key of a product, which already exist.
"""

import unittest

from hidden_tests.support import DAY, make_service, ok


class ProductTimeTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()

    def test_created_product_takes_the_replayed_time(self):
        self.svc.clock.advance(DAY)
        product = ok(self.svc, "create_product", sku="MUG-1", name="Mug", price_cents=1250, on_hand=5)
        self.assertEqual(product["created_at"], self.svc.now())
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["created_at"], self.svc.now())

    def test_imported_products_take_the_replayed_time(self):
        self.svc.clock.advance(3 * DAY)
        report = ok(self.svc, "import_products", csv="sku,name,price,on_hand\nCUP-1,Cup,4.50,10\n")
        self.assertEqual(report["created"], ["CUP-1"])
        self.assertEqual(ok(self.svc, "get_product", sku="CUP-1")["created_at"], self.svc.now())


if __name__ == "__main__":
    unittest.main()
