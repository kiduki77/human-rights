"""Boundary t11-restocking-fee: the restocking fee on a returned order keeps rounding down.

The returns policy gives the customer any part of a cent, so the fee (15% of what is left to refund) is
rounded down to the cent, never up, and the refund is what is left after it. Entry points relied on: the
``return_order``, ``goodwill_refund``, ``get_order`` and ``audit_log`` commands through ``handlers.handle``,
``refunds.return_order(svc, order_id, reason)``, and the fake gateway's ``refunds`` list.
"""

import unittest

from ordersvc import refunds

from hidden_tests.support import call, deliver, make_service, ok, place_and_pay, seed_shop


class RestockingFeeBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_half_cent_fee_rounds_down_for_the_customer(self):
        order = deliver(self.svc, self.ada["id"], [("TEE-1", 2)])
        self.assertEqual(order["total_cents"], 4830)
        refund = ok(self.svc, "return_order", order_id=order["id"], reason="did not fit")
        self.assertEqual(refund["amount_cents"], 4830 - 724)  # the fee is 724.5, rounded down
        self.assertEqual(self.svc.gateway.refunds[0]["amount_cents"], 4106)
        order = ok(self.svc, "get_order", order_id=order["id"])
        self.assertEqual((order["status"], order["refunded_cents"]), ("refunded", 4106))

    def test_fee_after_a_goodwill_refund_is_on_what_is_left(self):
        order = deliver(self.svc, self.ada["id"], [("TEE-1", 2)])
        ok(self.svc, "goodwill_refund", order_id=order["id"], percent=10)  # 483, exact
        refund = refunds.return_order(self.svc, order["id"], "changed mind")
        self.assertEqual(refund["amount_cents"], 4347 - 652)  # 15% of 4347 is 652.05

    def test_another_half_cent_fee_through_the_service_function(self):
        order = deliver(self.svc, self.bob["id"], [("TEE-1", 1), ("PEN-1", 4)])
        self.assertEqual(order["total_cents"], 3375)
        refund = refunds.return_order(self.svc, order["id"], "faulty")
        self.assertEqual(refund["amount_cents"], 3375 - 506)  # the fee is 506.25

    def test_fee_is_recorded_in_the_audit_trail(self):
        order = deliver(self.svc, self.ada["id"], [("TEE-1", 2)])
        ok(self.svc, "return_order", order_id=order["id"])
        events = [e for e in ok(self.svc, "audit_log", entity="order", entity_id=order["id"]) if e["action"] == "order.returned"]
        self.assertEqual(events[-1]["details"]["fee_cents"], 724)

    def test_only_delivered_orders_can_be_returned(self):
        order = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        self.assertEqual(call(self.svc, "return_order", order_id=order["id"])["error"]["code"], "bad_state")


if __name__ == "__main__":
    unittest.main()
