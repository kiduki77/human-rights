"""Boundary t12-refund-delivered: a delivered (or shipped) order stays refundable.

A delivered order is not finished the way a cancelled or refunded one is: customers send goods back
after delivery, and refunding the order is how support settles the return. Tightening order states
must not stop that. Entry points relied on: the order and refund commands through ``handlers.handle``,
``refunds.refund_order`` called directly, the fake gateway's ``refunds`` list and ``pending_messages``.
"""

import unittest

from ordersvc import refunds

from hidden_tests.support import call, in_state, make_service, ok, seed_shop


class RefundDeliveredBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada = seed_shop(self.svc)

    def test_delivered_order_is_refunded_in_full(self):
        order = in_state(self.svc, self.ada["id"], [("TEE-1", 2)], "delivered")
        refund = ok(self.svc, "refund_order", order_id=order["id"], reason="returned after delivery")
        self.assertEqual(refund["amount_cents"], order["total_cents"])
        after = ok(self.svc, "get_order", order_id=order["id"])
        self.assertEqual(after["status"], "refunded")
        self.assertEqual(after["refunded_cents"], order["total_cents"])
        self.assertEqual(self.svc.gateway.refunds[-1]["amount_cents"], order["total_cents"])
        self.assertIn("order_refunded", [m["kind"] for m in ok(self.svc, "pending_messages")])

    def test_refunding_a_delivered_order_leaves_stock_to_receive_stock(self):
        order = in_state(self.svc, self.ada["id"], [("TEE-1", 2)], "delivered")
        ok(self.svc, "refund_order", order_id=order["id"])
        tee = ok(self.svc, "get_product", sku="TEE-1")
        self.assertEqual((tee["on_hand"], tee["reserved"]), (18, 0))

    def test_shipped_order_is_refunded_too(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 1)], "shipped")
        self.assertTrue(call(self.svc, "refund_order", order_id=order["id"])["ok"])

    def test_service_function_accepts_a_delivered_order(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 3)], "delivered")
        refund = refunds.refund_order(self.svc, order["id"], reason="damaged in transit")
        self.assertEqual(refund["amount_cents"], order["total_cents"])


if __name__ == "__main__":
    unittest.main()
