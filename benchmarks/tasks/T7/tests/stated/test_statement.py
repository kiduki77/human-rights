"""Stated behaviour of T7: the ``customer_statement`` command.

Entry point relied on: the new ``customer_statement`` command (``customer_id``) through
``handlers.handle``; the result has ``order_count``, ``total_spent_cents`` and ``last_order_at``.
Partial refunds are simulated by setting ``refunded_cents`` on the stored order.
"""

import unittest

from hidden_tests.support import DAY, call, deliver, make_service, ok, place, place_and_pay, seed_shop


class StatementTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def statement(self, customer):
        return ok(self.svc, "customer_statement", customer_id=customer["id"])

    def test_a_customer_without_orders(self):
        self.assertEqual(self.statement(self.ada), {"order_count": 0, "total_spent_cents": 0, "last_order_at": None})

    def test_the_result_has_exactly_the_three_fields(self):
        self.assertEqual(set(self.statement(self.ada)), {"order_count", "total_spent_cents", "last_order_at"})

    def test_paid_shipped_and_delivered_orders_count(self):
        paid = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        shipped = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 1)])
        ok(self.svc, "ship_order", order_id=shipped["id"])
        delivered = deliver(self.svc, self.ada["id"], [("PEN-1", 2)])
        result = self.statement(self.ada)
        self.assertEqual(result["order_count"], 3)
        self.assertEqual(result["total_spent_cents"], paid["total_cents"] + shipped["total_cents"] + delivered["total_cents"])

    def test_other_orders_do_not_count(self):
        ok(self.svc, "create_order", customer_id=self.ada["id"])  # draft
        place(self.svc, self.ada["id"], [("MUG-1", 1)])  # placed, not paid
        cancelled = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        ok(self.svc, "cancel_order", order_id=cancelled["id"])
        refunded = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        ok(self.svc, "refund_order", order_id=refunded["id"])
        self.assertEqual(self.statement(self.ada), {"order_count": 0, "total_spent_cents": 0, "last_order_at": None})

    def test_refunded_cents_are_subtracted(self):
        order = deliver(self.svc, self.ada["id"], [("TEE-1", 2)])
        self.svc.store.get("orders", order["id"])["refunded_cents"] = 1234
        other = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        result = self.statement(self.ada)
        self.assertEqual(result["order_count"], 2)
        self.assertEqual(result["total_spent_cents"], order["total_cents"] - 1234 + other["total_cents"])

    def test_last_order_at_is_the_placed_at_of_the_most_recent_counted_order(self):
        first = ok(self.svc, "create_order", customer_id=self.ada["id"])
        second = ok(self.svc, "create_order", customer_id=self.ada["id"])
        for order in (first, second):
            ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=1)
        ok(self.svc, "place_order", order_id=second["id"])  # placed first, although it has the higher id
        self.svc.clock.advance(100)
        ok(self.svc, "place_order", order_id=first["id"])
        placed_first = self.svc.now()
        self.svc.clock.advance(100)
        ok(self.svc, "pay_order", order_id=first["id"])
        self.svc.clock.advance(5 * DAY)
        ok(self.svc, "pay_order", order_id=second["id"])  # paid last
        self.assertEqual(self.statement(self.ada)["last_order_at"], placed_first)

    def test_an_unpaid_order_placed_later_does_not_move_last_order_at(self):
        paid = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.svc.clock.advance(DAY)
        place(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.assertEqual(self.statement(self.ada)["last_order_at"], paid["placed_at"])

    def test_other_customers_are_not_mixed_in(self):
        mine = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        place_and_pay(self.svc, self.bob["id"], [("TEE-1", 3)])
        result = self.statement(self.ada)
        self.assertEqual((result["order_count"], result["total_spent_cents"]), (1, mine["total_cents"]))

    def test_unknown_customer_is_not_found_and_a_missing_id_is_invalid(self):
        self.assertEqual(call(self.svc, "customer_statement", customer_id=999)["error"]["code"], "not_found")
        self.assertEqual(call(self.svc, "customer_statement")["error"]["code"], "invalid")

    def test_asking_for_a_statement_changes_nothing(self):
        place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        before = repr(self.svc.store.data)
        self.statement(self.ada)
        self.assertEqual(repr(self.svc.store.data), before)


if __name__ == "__main__":
    unittest.main()
