"""Existing behaviour of ``list_orders`` without the new filter.

Entry point relied on: the ``list_orders`` command through ``handlers.handle``.
"""

import unittest

from hidden_tests.support import call, make_service, ok, place, seed_shop


class ListOrdersTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)
        self.first = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.second = place(self.svc, self.bob["id"], [("TEE-1", 1)])
        ok(self.svc, "cancel_order", order_id=self.first["id"])

    def test_lists_everything_in_id_order(self):
        self.assertEqual([o["id"] for o in ok(self.svc, "list_orders")], [self.first["id"], self.second["id"]])

    def test_status_and_customer_filters(self):
        self.assertEqual([o["id"] for o in ok(self.svc, "list_orders", status="cancelled")], [self.first["id"]])
        self.assertEqual([o["id"] for o in ok(self.svc, "list_orders", customer_id=self.bob["id"])], [self.second["id"]])
        self.assertEqual(ok(self.svc, "list_orders", customer_id=self.bob["id"], status="cancelled"), [])

    def test_bad_customer_id_type_is_reported(self):
        response = call(self.svc, "list_orders", customer_id="1")
        self.assertEqual(response["error"]["code"], "invalid")


if __name__ == "__main__":
    unittest.main()
