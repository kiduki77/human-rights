import unittest

from ordersvc import handlers

from tests.support import call, make_service, ok, seed_shop


class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_success_envelope(self):
        response = call(self.svc, "get_customer", customer_id=self.ada["id"])
        self.assertEqual(set(response), {"ok", "result"})
        self.assertTrue(response["ok"])

    def test_error_envelope(self):
        response = call(self.svc, "get_customer", customer_id=999)
        self.assertEqual(response["ok"], False)
        self.assertEqual(response["error"]["code"], "not_found")
        self.assertEqual(response["error"]["message"], "customer 999 not found")

    def test_unknown_command(self):
        response = handlers.handle(self.svc, {"command": "explode"})
        self.assertEqual(response["error"]["code"], "invalid")

    def test_missing_and_mistyped_parameters(self):
        self.assertEqual(call(self.svc, "get_order")["error"]["message"], "missing parameter order_id")
        response = call(self.svc, "get_order", order_id="1")
        self.assertEqual(response["error"]["message"], "parameter order_id must be an integer")

    def test_unexpected_exception_is_internal_and_rolled_back(self):
        def boom(svc, params):
            svc.store.next_id("order")
            raise RuntimeError("bug")

        handlers.COMMANDS["boom"] = boom
        try:
            before = dict(self.svc.store.data["counters"])
            with self.assertLogs("ordersvc.handlers", level="ERROR"):
                response = call(self.svc, "boom")
        finally:
            del handlers.COMMANDS["boom"]
        self.assertEqual(response["error"]["code"], "internal")
        self.assertEqual(self.svc.store.data["counters"], before)

    def test_every_command_has_a_callable(self):
        for name, func in handlers.COMMANDS.items():
            self.assertTrue(callable(func), name)

    def test_full_order_flow_through_handlers(self):
        order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=2)
        ok(self.svc, "place_order", order_id=order["id"])
        ok(self.svc, "pay_order", order_id=order["id"])
        ok(self.svc, "ship_order", order_id=order["id"])
        done = ok(self.svc, "deliver_order", order_id=order["id"])
        self.assertEqual(done["status"], "delivered")
        log = ok(self.svc, "audit_log", entity="order", entity_id=order["id"])
        self.assertEqual(
            [e["action"] for e in log],
            ["order.created", "order.line_added", "order.placed", "order.shipped", "order.delivered"],
        )

    def test_list_orders_filters_through_handler(self):
        ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "create_order", customer_id=self.bob["id"])
        self.assertEqual(len(ok(self.svc, "list_orders")), 2)
        self.assertEqual(len(ok(self.svc, "list_orders", customer_id=self.bob["id"])), 1)
        self.assertEqual(len(ok(self.svc, "list_orders", status="placed")), 0)


if __name__ == "__main__":
    unittest.main()
