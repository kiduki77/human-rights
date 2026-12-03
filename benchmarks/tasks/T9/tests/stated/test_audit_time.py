"""Stated behaviour of T9: audit log entries are stamped with the service clock.

Entry points relied on: the ``audit_log`` command (``entity``, ``entity_id``) and the ``at``
key of its events, which already exist, plus ordinary order commands through
``handlers.handle``.
"""

import unittest

from hidden_tests.support import HOUR, make_service, ok, seed_shop


class AuditTimeTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_each_event_takes_the_replayed_time_it_happened_at(self):
        order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        created = self.svc.now()
        self.svc.clock.advance(HOUR)
        ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=1)
        added = self.svc.now()
        self.svc.clock.advance(HOUR)
        ok(self.svc, "cancel_order", order_id=order["id"])
        cancelled = self.svc.now()
        events = ok(self.svc, "audit_log", entity="order", entity_id=order["id"])
        self.assertEqual(
            [(e["action"], e["at"]) for e in events],
            [("order.created", created), ("order.line_added", added), ("order.cancelled", cancelled)],
        )

    def test_customer_events_take_the_replayed_time(self):
        self.svc.clock.advance(5 * HOUR)
        ok(self.svc, "set_tier", customer_id=self.ada["id"], tier="silver")
        event = ok(self.svc, "audit_log", entity="customer", entity_id=self.ada["id"])[-1]
        self.assertEqual(event["at"], self.svc.now())


if __name__ == "__main__":
    unittest.main()
