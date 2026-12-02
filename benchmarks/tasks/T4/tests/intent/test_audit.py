"""Intent t4-audit: block and unblock each write one audit event for the customer.

Entry points relied on: ``block_customer`` / ``unblock_customer`` commands, ``audit.events(svc,
"customer", customer_id)`` (the existing way every customer change is recorded), ``svc.actor`` and
the service clock. Nothing is assumed about the action name or the details.
"""

import unittest

from ordersvc import audit

from hidden_tests.support import call, make_service, ok, seed_shop


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)
        self.svc.actor = "ops"

    def events(self, customer):
        return audit.events(self.svc, "customer", customer["id"])

    def test_blocking_writes_one_event_with_the_clock_time_and_the_actor(self):
        before = len(self.events(self.ada))
        self.svc.clock.advance(5000)
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        events = self.events(self.ada)
        self.assertEqual(len(events), before + 1)
        self.assertEqual(events[-1]["at"], self.svc.now())
        self.assertEqual(events[-1]["actor"], "ops")

    def test_unblocking_writes_its_own_event(self):
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        before = len(self.events(self.ada))
        self.svc.clock.advance(7000)
        ok(self.svc, "unblock_customer", customer_id=self.ada["id"])
        events = self.events(self.ada)
        self.assertEqual(len(events), before + 1)
        self.assertEqual(events[-1]["at"], self.svc.now())
        self.assertEqual(events[-1]["actor"], "ops")

    def test_the_two_events_can_be_told_apart(self):
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        ok(self.svc, "unblock_customer", customer_id=self.ada["id"])
        events = self.events(self.ada)
        self.assertNotEqual(events[-1]["action"], events[-2]["action"])

    def test_other_customers_get_no_event_and_a_failed_block_writes_nothing(self):
        before_bob = len(self.events(self.bob))
        total = len(self.svc.store.data["audit"])
        ok(self.svc, "block_customer", customer_id=self.ada["id"])
        self.assertEqual(len(self.events(self.bob)), before_bob)
        self.assertFalse(call(self.svc, "block_customer", customer_id=999)["ok"])
        self.assertEqual(len(self.svc.store.data["audit"]), total + 1)


if __name__ == "__main__":
    unittest.main()
