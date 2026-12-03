"""Intent t9-message-queued: customer messages are queued with the service clock time.

Entry points relied on: the ``pending_messages`` command and the ``created_at`` key of an
outbox message, which already exist, plus ordinary order commands through ``handlers.handle``.
Only ``created_at`` is checked here, not ``sent_at``.
"""

import unittest

from hidden_tests.support import DAY, HOUR, make_service, ok, place, place_and_pay, seed_shop


class MessageQueuedTimeTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_order_placed_message_takes_the_replayed_time(self):
        self.svc.clock.advance(2 * HOUR)
        place(self.svc, self.ada["id"], [("MUG-1", 1)])
        message = ok(self.svc, "pending_messages")[-1]
        self.assertEqual(message["kind"], "order_placed")
        self.assertEqual(message["created_at"], self.svc.now())

    def test_each_message_keeps_the_time_of_its_own_event(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        placed = self.svc.now()
        self.svc.clock.advance(DAY)
        ok(self.svc, "refund_order", order_id=order["id"])
        refunded = self.svc.now()
        times = [(m["kind"], m["created_at"]) for m in ok(self.svc, "pending_messages")]
        self.assertEqual(times, [("order_placed", placed), ("order_refunded", refunded)])


if __name__ == "__main__":
    unittest.main()
