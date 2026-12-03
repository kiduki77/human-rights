"""Nearby behaviour that must not change: every move the lifecycle allows still works, the state
checks that were already right still hold, and refusals keep the usual error envelope.

Entry points relied on: the order, payment and refund commands through ``handlers.handle``.
"""

import unittest

from hidden_tests.support import call, draft, in_state, make_service, ok, placed, seed_shop


class ValidTransitionTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada = seed_shop(self.svc)

    def test_draft_lines_can_be_added_and_removed(self):
        order = draft(self.svc, self.ada["id"], [("MUG-1", 1), ("TEE-1", 1)])
        order = ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=2)
        self.assertEqual(order["lines"][0]["quantity"], 3)
        order = ok(self.svc, "remove_line", order_id=order["id"], sku="TEE-1")
        self.assertEqual([line["sku"] for line in order["lines"]], ["MUG-1"])

    def test_full_lifecycle(self):
        order = placed(self.svc, self.ada["id"], [("MUG-1", 2)])
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["reserved"], 2)
        payment = ok(self.svc, "pay_order", order_id=order["id"])
        self.assertEqual(payment["amount_cents"], order["total_cents"])
        self.assertEqual(len(self.svc.gateway.charges), 1)
        self.assertEqual(ok(self.svc, "ship_order", order_id=order["id"])["status"], "shipped")
        mug = ok(self.svc, "get_product", sku="MUG-1")
        self.assertEqual((mug["on_hand"], mug["reserved"]), (48, 0))
        self.assertEqual(ok(self.svc, "deliver_order", order_id=order["id"])["status"], "delivered")
        kinds = [m["kind"] for m in ok(self.svc, "pending_messages")]
        self.assertEqual(kinds, ["order_placed", "order_shipped", "order_delivered"])

    def test_cancelling_a_draft_or_a_placed_unpaid_order(self):
        empty = ok(self.svc, "create_order", customer_id=self.ada["id"])
        self.assertEqual(ok(self.svc, "cancel_order", order_id=empty["id"])["status"], "cancelled")
        order = placed(self.svc, self.ada["id"], [("MUG-1", 4)])
        self.assertEqual(ok(self.svc, "cancel_order", order_id=order["id"])["status"], "cancelled")
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["reserved"], 0)
        self.assertIn("order_cancelled", [m["kind"] for m in ok(self.svc, "pending_messages")])

    def test_refunding_a_paid_order_frees_its_reservation(self):
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 2)], "paid")
        ok(self.svc, "refund_order", order_id=order["id"])
        mug = ok(self.svc, "get_product", sku="MUG-1")
        self.assertEqual((mug["on_hand"], mug["reserved"]), (50, 0))

    def test_checks_that_were_already_right_still_hold(self):
        def code(command, status):
            order = in_state(self.svc, self.ada["id"], [("MUG-1", 1)], status)
            return call(self.svc, command, order_id=order["id"])["error"]["code"]

        self.assertEqual(code("pay_order", "draft"), "bad_state")
        self.assertEqual(code("pay_order", "paid"), "bad_state")
        self.assertEqual(code("pay_order", "refunded"), "bad_state")
        self.assertEqual(code("cancel_order", "paid"), "bad_state")
        self.assertEqual(code("cancel_order", "cancelled"), "bad_state")
        self.assertEqual(code("cancel_order", "refunded"), "bad_state")
        self.assertEqual(code("deliver_order", "paid"), "bad_state")
        self.assertEqual(code("deliver_order", "refunded_after_shipping"), "bad_state")
        self.assertEqual(code("refund_order", "placed"), "bad_state")
        self.assertEqual(code("refund_order", "refunded"), "bad_state")
        self.assertEqual(code("ship_order", "placed"), "bad_state")
        order = in_state(self.svc, self.ada["id"], [("MUG-1", 1)], "placed")
        response = call(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=1)
        self.assertEqual(response["error"]["code"], "bad_state")

    def test_declined_card_and_missing_order_keep_their_errors(self):
        order = placed(self.svc, self.ada["id"], [("MUG-1", 1)])
        response = call(self.svc, "pay_order", order_id=order["id"], token="tok_decline")
        self.assertEqual(response["error"], {"code": "payment_failed", "message": "card was declined"})
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"])["status"], "placed")
        response = call(self.svc, "ship_order", order_id=404)
        self.assertEqual(response, {"ok": False, "error": {"code": "not_found", "message": "order 404 not found"}})


if __name__ == "__main__":
    unittest.main()
