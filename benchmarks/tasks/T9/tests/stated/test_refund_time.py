"""Stated behaviour of T9: refunds are stamped with the service clock.

Entry points relied on: the ``refund_order``, ``list_refunds``, ``export_csv`` (kind
``refunds``) and ``ledger`` commands through ``handlers.handle``, and the ``created_at`` key
of a refund, which already exists.
"""

import unittest

from hidden_tests.support import DAY, HOUR, make_service, ok, place_and_pay, seed_shop


class RefundTimeTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_refund_takes_the_replayed_time(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        self.svc.clock.advance(3 * HOUR)
        refund = ok(self.svc, "refund_order", order_id=order["id"], reason="changed mind")
        self.assertEqual(refund["created_at"], self.svc.now())

    def test_listed_refunds_keep_their_own_times(self):
        one = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        two = place_and_pay(self.svc, self.bob["id"], [("TEE-1", 1)])
        ok(self.svc, "refund_order", order_id=one["id"])
        first = self.svc.now()
        self.svc.clock.advance(2 * DAY)
        ok(self.svc, "refund_order", order_id=two["id"])
        second = self.svc.now()
        times = [r["created_at"] for r in ok(self.svc, "list_refunds")]
        self.assertEqual(times, [first, second])

    def test_refunds_export_shows_the_replayed_time(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.svc.clock.advance(DAY)
        ok(self.svc, "refund_order", order_id=order["id"], reason="late")
        rows = ok(self.svc, "export_csv", kind="refunds")["csv"].splitlines()
        self.assertEqual(rows[1].split(",")[-1], str(self.svc.now()))

    def test_ledger_puts_the_refund_on_the_replayed_day(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.svc.clock.advance(DAY)
        ok(self.svc, "refund_order", order_id=order["id"])
        entries = ok(self.svc, "ledger")["entries"]
        refund_entry = [e for e in entries if e["kind"] == "refund"][0]
        self.assertEqual(refund_entry["at"], self.svc.now())
        self.assertEqual([e["kind"] for e in entries], ["payment", "refund"])


if __name__ == "__main__":
    unittest.main()
