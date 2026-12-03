"""Nearby behaviour that must not change: valid numbers are still accepted, the checks that were
already right still hold, and refusals keep the usual error envelope.

Entry points relied on: product, stock and order commands through ``handlers.handle``.
"""

import unittest

from hidden_tests.support import call, make_service, ok, seed_shop


class ValidValuesTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada = seed_shop(self.svc)

    def test_positive_quantities_and_prices_are_accepted(self):
        order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=1)
        order = ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=4)
        self.assertEqual(order["lines"][0]["quantity"], 5)
        self.assertEqual(ok(self.svc, "set_price", sku="MUG-1", price_cents=1)["price_cents"], 1)
        self.assertEqual(ok(self.svc, "set_price", sku="TEE-1", price_cents=2500)["price_cents"], 2500)
        self.assertEqual(ok(self.svc, "receive_stock", sku="MUG-1", quantity=1)["on_hand"], 51)
        self.assertEqual(ok(self.svc, "write_off", sku="MUG-1", quantity=1, reason="dropped")["on_hand"], 50)

    def test_create_product_with_one_cent_and_no_stock(self):
        product = ok(self.svc, "create_product", sku="PEN-1", name="Pen", price_cents=1)
        self.assertEqual((product["price_cents"], product["on_hand"]), (1, 0))

    def test_checks_that_were_already_right_still_hold(self):
        order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        self.assertEqual(call(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=0)["error"]["code"], "invalid")
        self.assertEqual(call(self.svc, "create_product", sku="Z", name="Z", price_cents=0)["error"]["code"], "invalid")
        self.assertEqual(call(self.svc, "create_product", sku="Z", name="Z", price_cents=100, on_hand=-1)["error"]["code"], "invalid")
        self.assertEqual(call(self.svc, "write_off", sku="MUG-1", quantity=51, reason="x")["error"]["code"], "out_of_stock")

    def test_non_integers_are_still_refused_by_the_handler(self):
        response = call(self.svc, "set_price", sku="MUG-1", price_cents="12.50")
        self.assertEqual(response["error"], {"code": "invalid", "message": "parameter price_cents must be an integer"})
        response = call(self.svc, "add_line", order_id=1, sku="MUG-1", quantity=1.5)
        self.assertEqual(response["error"]["code"], "invalid")

    def test_refusals_keep_the_error_envelope(self):
        response = call(self.svc, "set_price", sku="NOPE", price_cents=100)
        self.assertEqual(response, {"ok": False, "error": {"code": "not_found", "message": "product NOPE not found"}})


if __name__ == "__main__":
    unittest.main()
