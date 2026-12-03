"""Intent t5-input: new products and lookups use the normalized form from now on.

Entry points relied on: the ``create_product``, ``get_product``, ``add_line``, ``remove_line`` and
``receive_stock`` commands through ``handlers.handle``.
"""

import unittest

from hidden_tests.support import call, make_service, ok, seed_shop


class InputTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)

    def test_a_new_product_is_stored_with_the_normalized_sku(self):
        product = ok(self.svc, "create_product", sku="  cap-1 ", name="Cap", price_cents=900, on_hand=3)
        self.assertEqual(product["sku"], "CAP-1")
        self.assertEqual(ok(self.svc, "get_product", sku="CAP-1")["name"], "Cap")

    def test_a_sku_that_normalizes_to_an_existing_one_is_a_conflict(self):
        response = call(self.svc, "create_product", sku=" mug-1", name="Another mug", price_cents=900)
        self.assertEqual(response["error"]["code"], "conflict")
        self.assertEqual(len(ok(self.svc, "list_products")), 3)

    def test_a_blank_sku_is_still_invalid(self):
        self.assertEqual(call(self.svc, "create_product", sku="   ", name="x", price_cents=100)["error"]["code"], "invalid")

    def test_lookups_accept_any_case_and_spaces(self):
        self.assertEqual(ok(self.svc, "get_product", sku=" mug-1 ")["sku"], "MUG-1")
        ok(self.svc, "receive_stock", sku="mug-1", quantity=5)
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["on_hand"], 55)

    def test_order_lines_accept_any_case_and_store_the_normalized_sku(self):
        order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=order["id"], sku="mug-1", quantity=1)
        updated = ok(self.svc, "add_line", order_id=order["id"], sku=" MUG-1 ", quantity=2)
        self.assertEqual([(l["sku"], l["quantity"]) for l in updated["lines"]], [("MUG-1", 3)])
        after = ok(self.svc, "remove_line", order_id=order["id"], sku="mug-1")
        self.assertEqual(after["lines"], [])


if __name__ == "__main__":
    unittest.main()
