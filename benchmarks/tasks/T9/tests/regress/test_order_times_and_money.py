"""Existing behaviour near the T9 change that must not move.

Order lifecycle timestamps already follow the service clock; refund amounts, the ledger
balance, the outbox and stock history keep working as before.

Entry points relied on: order, payment, refund, ledger, message and stock commands through
``handlers.handle``.
"""

import unittest

from hidden_tests.support import DAY, HOUR, call, make_service, ok, place, place_and_pay, seed_shop


class OrderTimeRegressionTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_lifecycle_timestamps_follow_the_service_clock(self):
        draft = ok(self.svc, "create_order", customer_id=self.ada["id"])
        self.assertEqual(draft["created_at"], self.svc.now())
        ok(self.svc, "add_line", order_id=draft["id"], sku="MUG-1", quantity=1)
        self.svc.clock.advance(HOUR)
        placed = ok(self.svc, "place_order", order_id=draft["id"])
        self.assertEqual(placed["placed_at"], self.svc.now())
        self.svc.clock.advance(HOUR)
        ok(self.svc, "pay_order", order_id=draft["id"])
        paid = ok(self.svc, "get_order", order_id=draft["id"])
        self.assertEqual(paid["paid_at"], self.svc.now())
        self.svc.clock.advance(DAY)
        shipped = ok(self.svc, "ship_order", order_id=draft["id"])
        self.assertEqual(shipped["shipped_at"], self.svc.now())

    def test_cancelled_time_follows_the_service_clock(self):
        order = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.svc.clock.advance(HOUR)
        cancelled = ok(self.svc, "cancel_order", order_id=order["id"])
        self.assertEqual(cancelled["cancelled_at"], self.svc.now())

    def test_customer_created_time_follows_the_service_clock(self):
        self.svc.clock.advance(HOUR)
        carl = ok(self.svc, "create_customer", name="Carl", email="carl@example.com")
        self.assertEqual(carl["created_at"], self.svc.now())

    def test_refund_amounts_and_ledger_balance(self):
        one = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        two = place_and_pay(self.svc, self.bob["id"], [("TEE-1", 1)])
        refund = ok(self.svc, "refund_order", order_id=one["id"], reason="changed mind")
        self.assertEqual(refund["amount_cents"], one["total_cents"])
        self.assertEqual(refund["reason"], "changed mind")
        self.assertEqual(ok(self.svc, "get_order", order_id=one["id"])["status"], "refunded")
        self.assertEqual(ok(self.svc, "ledger")["balance_cents"], two["total_cents"])
        self.assertEqual(call(self.svc, "refund_order", order_id=one["id"])["error"]["code"], "bad_state")

    def test_outbox_and_sending(self):
        place(self.svc, self.ada["id"], [("MUG-1", 1)])
        message = ok(self.svc, "pending_messages")[0]
        self.assertEqual((message["kind"], message["to"], message["sent_at"]), ("order_placed", "ada@example.com", None))
        ok(self.svc, "mark_message_sent", message_id=message["id"])
        self.assertEqual(ok(self.svc, "pending_messages"), [])
        self.assertEqual(call(self.svc, "mark_message_sent", message_id=message["id"])["error"]["code"], "bad_state")

    def test_stock_history_changes(self):
        ok(self.svc, "receive_stock", sku="MUG-1", quantity=10)
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 4)])
        ok(self.svc, "ship_order", order_id=order["id"])
        moves = ok(self.svc, "stock_history", sku="MUG-1")
        self.assertEqual(
            [(m["action"], m["change"], m["on_hand"]) for m in moves],
            [("inventory.received", 10, 60), ("inventory.reserved", 0, 60), ("inventory.shipped", -4, 56)],
        )


if __name__ == "__main__":
    unittest.main()
