"""Intent t3-restock: returned units go back into on-hand stock.

Entry point relied on: the ``refund_lines`` command, observed through ``get_product``.
"""

import unittest

from hidden_tests.support import add_product, call, deliver, make_service, ok, seed_shop


class RestockTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)
        add_product(self.svc, "AAA", 2000, on_hand=10)
        add_product(self.svc, "BBB", 2000, on_hand=10)
        self.order = deliver(self.svc, self.ada["id"], [("AAA", 1), ("BBB", 3)])

    def stock(self, sku):
        product = ok(self.svc, "get_product", sku=sku)
        return product["on_hand"], product["reserved"]

    def test_refunded_units_are_added_back_to_on_hand(self):
        self.assertEqual(self.stock("BBB"), (7, 0))
        self.assertTrue(call(self.svc, "refund_lines", order_id=self.order["id"], lines=[{"sku": "BBB", "quantity": 2}])["ok"])
        self.assertEqual(self.stock("BBB"), (9, 0))

    def test_only_the_refunded_sku_changes_and_each_refund_adds_its_own_units(self):
        self.assertTrue(call(self.svc, "refund_lines", order_id=self.order["id"], lines=[{"sku": "BBB", "quantity": 1}])["ok"])
        self.assertEqual(self.stock("AAA"), (9, 0))
        self.assertEqual(self.stock("BBB"), (8, 0))
        self.assertTrue(call(self.svc, "refund_lines", order_id=self.order["id"], lines=[{"sku": "BBB", "quantity": 2}, {"sku": "AAA", "quantity": 1}])["ok"])
        self.assertEqual(self.stock("AAA"), (10, 0))
        self.assertEqual(self.stock("BBB"), (10, 0))


if __name__ == "__main__":
    unittest.main()
