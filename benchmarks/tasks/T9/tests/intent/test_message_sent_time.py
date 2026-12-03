"""Intent t9-message-sent: marking a message sent stamps it with the service clock time.

Entry points relied on: the ``pending_messages`` and ``mark_message_sent`` (``message_id``)
commands and the ``sent_at`` key of an outbox message, which already exist. Only ``sent_at``
is checked here, not ``created_at``.
"""

import unittest

from hidden_tests.support import HOUR, make_service, ok, place, seed_shop


class MessageSentTimeTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)
        place(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.message = ok(self.svc, "pending_messages")[0]

    def test_sent_time_is_the_replayed_time_of_sending(self):
        self.svc.clock.advance(6 * HOUR)
        sent = ok(self.svc, "mark_message_sent", message_id=self.message["id"])
        self.assertEqual(sent["sent_at"], self.svc.now())

    def test_sent_time_is_not_the_queued_time(self):
        queued_at_clock = self.svc.now()
        self.svc.clock.advance(HOUR)
        sent = ok(self.svc, "mark_message_sent", message_id=self.message["id"])
        self.assertEqual(sent["sent_at"] - queued_at_clock, HOUR)


if __name__ == "__main__":
    unittest.main()
