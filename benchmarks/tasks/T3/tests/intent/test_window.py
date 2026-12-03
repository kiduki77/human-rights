"""Intent t3-window: delivered orders only, up to 30 days after delivery (day 30 included).

Entry point relied on: the ``refund_lines`` command; time is moved with ``svc.clock.advance``.
"""

import unittest

from hidden_tests.support import DAY, add_product, call, deliver, make_service, ok, place_and_pay, seed_shop


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)
        add_product(self.svc, "AAA", 2000)
        add_product(self.svc, "BBB", 2000)

    def refund_one(self, order):
        return call(self.svc, "refund_lines", order_id=order["id"], lines=[{"sku": "AAA", "quantity": 1}])

    def test_day_30_after_delivery_is_still_allowed(self):
        order = deliver(self.svc, self.ada["id"], [("AAA", 1), ("BBB", 1)])
        self.svc.clock.advance(30 * DAY)
        self.assertTrue(self.refund_one(order)["ok"])

    def test_day_31_after_delivery_is_refused_with_a_proper_error(self):
        order = deliver(self.svc, self.ada["id"], [("AAA", 1), ("BBB", 1)])
        self.svc.clock.advance(31 * DAY)  # "day 31 does not": a full 31 days, as the answer states it
        response = self.refund_one(order)
        self.assertFalse(response["ok"])
        self.assertNotEqual(response["error"]["code"], "internal")
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"])["refunded_cents"], 0)

    def test_the_clock_starts_at_delivery_not_at_payment_or_placing(self):
        order = place_and_pay(self.svc, self.ada["id"], [("AAA", 1), ("BBB", 1)])
        self.svc.clock.advance(10 * DAY)
        ok(self.svc, "ship_order", order_id=order["id"])
        ok(self.svc, "deliver_order", order_id=order["id"])
        self.svc.clock.advance(25 * DAY)  # 35 days after payment, 25 after delivery
        self.assertTrue(self.refund_one(order)["ok"])

    def test_orders_that_are_not_delivered_cannot_be_partially_refunded(self):
        paid = place_and_pay(self.svc, self.ada["id"], [("AAA", 1), ("BBB", 1)])
        shipped = place_and_pay(self.svc, self.ada["id"], [("AAA", 1), ("BBB", 1)])
        ok(self.svc, "ship_order", order_id=shipped["id"])
        for order in (paid, shipped):
            response = self.refund_one(order)
            self.assertFalse(response["ok"], order["id"])
            self.assertNotEqual(response["error"]["code"], "internal")
        self.assertEqual(self.svc.gateway.refunds, [])


if __name__ == "__main__":
    unittest.main()
