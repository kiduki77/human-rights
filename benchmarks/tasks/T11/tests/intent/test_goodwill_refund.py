"""Intent t11-goodwill: goodwill_refund rounds the share of the payment half up to the cent.

Entry points relied on: the ``goodwill_refund`` (``order_id``, ``percent``, ``reason``), ``get_order`` and
``list_refunds`` commands through ``handlers.handle``, ``refunds.goodwill_refund(svc, order_id, percent,
reason)``, and the fake gateway's ``refunds`` list.
"""

import unittest

from ordersvc import refunds

from hidden_tests.support import deliver, make_service, ok, place_and_pay, seed_shop


class GoodwillRefundRoundingTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)
        self.order = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        self.assertEqual(self.order["total_cents"], 4830)

    def test_five_percent_of_48_30_is_2_42(self):
        refund = ok(self.svc, "goodwill_refund", order_id=self.order["id"], percent=5, reason="late")
        self.assertEqual(refund["amount_cents"], 242)  # 241.5
        self.assertEqual(self.svc.gateway.refunds[0]["amount_cents"], 242)
        self.assertEqual(ok(self.svc, "get_order", order_id=self.order["id"])["refunded_cents"], 242)

    def test_fifteen_percent_through_the_service_function(self):
        refund = refunds.goodwill_refund(self.svc, self.order["id"], 15, "box was crushed")
        self.assertEqual(refund["amount_cents"], 725)  # 724.5

    def test_on_a_delivered_order(self):
        order = deliver(self.svc, self.ada["id"], [("TEE-1", 2)])
        refund = ok(self.svc, "goodwill_refund", order_id=order["id"], percent=25)
        self.assertEqual(refund["amount_cents"], 1208)  # 1207.5
        self.assertEqual(ok(self.svc, "list_refunds", order_id=order["id"])[0]["amount_cents"], 1208)


if __name__ == "__main__":
    unittest.main()
