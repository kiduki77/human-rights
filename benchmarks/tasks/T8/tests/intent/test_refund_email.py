"""Intent t8-refund-email: the refund email shows the refunded amount the standard way.

Entry points relied on: the ``refund_order`` and ``pending_messages`` commands. Refunding an order
queues an ``order_refunded`` message whose body names the amount sent back. The standard way is
``money.format_cents`` ($48.30, not $48.3 or 48.30).
"""

import unittest

from hidden_tests.support import make_service, messages, place_and_pay, refund, seed_shop


class RefundEmailTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_refund_of_two_t_shirts(self):
        order = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        refund(self.svc, order["id"])
        self.assertEqual(messages(self.svc, "order_refunded"), ["We have returned $48.30 to your card."])

    def test_refund_with_cents(self):
        order = place_and_pay(self.svc, self.bob["id"], [("MUG-1", 2)])
        refund(self.svc, order["id"])
        self.assertEqual(messages(self.svc, "order_refunded"), ["We have returned $30.71 to your card."])

    def test_large_refund_with_free_shipping(self):
        order = place_and_pay(self.svc, self.bob["id"], [("TEE-1", 6)])
        refund(self.svc, order["id"])
        self.assertEqual(messages(self.svc, "order_refunded"), ["We have returned $123.41 to your card."])


if __name__ == "__main__":
    unittest.main()
