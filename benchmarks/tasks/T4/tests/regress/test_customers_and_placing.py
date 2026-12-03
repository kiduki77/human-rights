"""Existing behaviour of customers and placing that must not change.

Entry points relied on: the customer and order commands through ``handlers.handle``.
"""

import unittest

from ordersvc import audit

from hidden_tests.support import call, make_service, ok, place, seed_shop


class CustomerRegressionTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_customer_fields_and_validation(self):
        customer = ok(self.svc, "get_customer", customer_id=self.ada["id"])
        for key, value in (("name", "Ada"), ("email", "ada@example.com"), ("tier", "standard")):
            self.assertEqual(customer[key], value)
        self.assertEqual(call(self.svc, "create_customer", name="Dup", email="ADA@example.com")["error"]["code"], "conflict")
        self.assertEqual(call(self.svc, "create_customer", name="", email="x@example.com")["error"]["code"], "invalid")
        self.assertEqual(call(self.svc, "get_customer", customer_id=99)["error"]["message"], "customer 99 not found")

    def test_tier_and_email_changes_still_audit(self):
        ok(self.svc, "set_tier", customer_id=self.ada["id"], tier="silver")
        ok(self.svc, "update_email", customer_id=self.ada["id"], email="ada@new.example.com")
        actions = [e["action"] for e in audit.events(self.svc, "customer", self.ada["id"])]
        self.assertEqual(actions, ["customer.created", "customer.tier_changed", "customer.email_changed"])

    def test_placing_reserves_stock_and_prices_by_tier(self):
        order = place(self.svc, self.bob["id"], [("MUG-1", 2), ("TEE-1", 1)])
        self.assertEqual((order["status"], order["subtotal_cents"], order["discount_cents"]), ("placed", 4500, 225))
        product = ok(self.svc, "get_product", sku="MUG-1")
        self.assertEqual(product["reserved"], 2)

    def test_placing_errors_are_unchanged(self):
        empty = ok(self.svc, "create_order", customer_id=self.ada["id"])
        self.assertEqual(call(self.svc, "place_order", order_id=empty["id"])["error"]["message"], f"order {empty['id']} has no lines")
        short = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=short["id"], sku="TEE-1", quantity=21)
        self.assertEqual(call(self.svc, "place_order", order_id=short["id"])["error"]["code"], "out_of_stock")
        placed = place(self.svc, self.ada["id"], [("PEN-1", 1)])
        self.assertEqual(call(self.svc, "place_order", order_id=placed["id"])["error"]["code"], "bad_state")

    def test_list_customers_by_tier(self):
        self.assertEqual([c["name"] for c in ok(self.svc, "list_customers", tier="gold")], ["Bob"])


if __name__ == "__main__":
    unittest.main()
