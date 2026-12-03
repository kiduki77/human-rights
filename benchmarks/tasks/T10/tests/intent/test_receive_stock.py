"""Intent t10-receive: receive_stock refuses a zero or negative quantity.

Entry points relied on: the ``receive_stock`` and ``get_product`` commands through
``handlers.handle``, ``inventory.receive_stock(svc, sku, quantity, note)`` and ``audit.events`` to
check that the refusal happens before stock or the audit trail changes.
"""

import unittest

from ordersvc import audit, inventory
from ordersvc.errors import ServiceError

from hidden_tests.support import call, make_service, ok, seed_shop, snapshot


class ReceiveStockTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        seed_shop(self.svc)
        self.mug = ok(self.svc, "get_product", sku="MUG-1")

    def assert_refused(self, quantity):
        events = len(audit.events(self.svc, "product", self.mug["id"]))
        response = call(self.svc, "receive_stock", sku="MUG-1", quantity=quantity, note="supplier")
        self.assertFalse(response["ok"], response)
        self.assertEqual(response["error"]["code"], "invalid")
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["on_hand"], 50)
        self.assertEqual(len(audit.events(self.svc, "product", self.mug["id"])), events)

    def test_negative_quantity_is_refused(self):
        self.assert_refused(-3)

    def test_zero_is_refused(self):
        self.assert_refused(0)

    def test_service_function_refuses_before_changing_anything(self):
        for quantity in (-3, 0):
            before = snapshot(self.svc)
            with self.assertRaises(ServiceError):
                inventory.receive_stock(self.svc, "MUG-1", quantity, note="supplier")
            self.assertEqual(snapshot(self.svc), before)


if __name__ == "__main__":
    unittest.main()
