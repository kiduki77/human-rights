"""Intent t4-errors: the refusal is a ServiceError raised before anything changes.

Entry points relied on: ``orders.place_order(svc, order_id)`` for the exception, the
``place_order`` command for the envelope, and the ``block_customer`` command.
"""

import copy
import unittest

from ordersvc import orders
from ordersvc.errors import ServiceError

from hidden_tests.support import call, make_service, ok, seed_shop


class RefusalTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)
        self.order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=self.order["id"], sku="MUG-1", quantity=3)
        ok(self.svc, "block_customer", customer_id=self.ada["id"])

    def test_service_function_raises_a_service_error(self):
        with self.assertRaises(ServiceError) as caught:
            orders.place_order(self.svc, self.order["id"])
        self.assertTrue(caught.exception.message)
        self.assertTrue(caught.exception.code)

    def test_nothing_is_reserved_or_recorded_when_the_service_function_refuses(self):
        before = copy.deepcopy(ok(self.svc, "get_product", sku="MUG-1"))
        placed_events = [e for e in self.svc.store.data["audit"] if e["action"] == "order.placed"]
        with self.assertRaises(ServiceError):
            orders.place_order(self.svc, self.order["id"])
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1"), before)
        self.assertEqual(ok(self.svc, "pending_messages"), [])
        self.assertEqual([e for e in self.svc.store.data["audit"] if e["action"] == "order.placed"], placed_events)
        self.assertEqual(ok(self.svc, "get_order", order_id=self.order["id"])["status"], "draft")

    def test_handler_returns_the_normal_error_envelope(self):
        response = call(self.svc, "place_order", order_id=self.order["id"])
        self.assertFalse(response["ok"])
        self.assertNotEqual(response["error"]["code"], "internal")
        self.assertTrue(response["error"]["message"])
        self.assertEqual(set(response["error"]) - {"details"}, {"code", "message"})


if __name__ == "__main__":
    unittest.main()
