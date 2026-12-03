"""Stated: the order confirmation email shows the total the standard way, $48.30 and not $48.3.

Entry points relied on: the ``pending_messages`` command (the outbox) and the documented order
commands. Placing an order queues an ``order_placed`` message whose body names the total.
"""

import unittest

from hidden_tests.support import add_product, make_service, messages, place, seed_shop


class OrderEmailTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_two_t_shirts_from_the_request(self):
        place(self.svc, self.ada["id"], [("TEE-1", 2)])
        self.assertEqual(messages(self.svc, "order_placed"), ["Thank you. Your order total is $48.30."])

    def test_cents_are_kept(self):
        place(self.svc, self.bob["id"], [("MUG-1", 2)])
        self.assertEqual(messages(self.svc, "order_placed"), ["Thank you. Your order total is $30.71."])

    def test_large_total(self):
        add_product(self.svc, "DESK-1", 100000, name="Desk")
        place(self.svc, self.ada["id"], [("DESK-1", 1)])
        self.assertEqual(messages(self.svc, "order_placed"), ["Thank you. Your order total is $1082.50."])


if __name__ == "__main__":
    unittest.main()
