"""Existing behaviour of ``refund_order`` that must not change.

Entry points relied on: the ``refund_order``, ``list_refunds``, ``get_order`` and ``get_product``
commands through ``handlers.handle``.
"""

import unittest

from hidden_tests.support import call, deliver, make_service, ok, place, place_and_pay, seed_shop


class FullRefundTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_paid_order_is_refunded_in_full_and_its_reservation_released(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        ok(self.svc, "refund_order", order_id=order["id"], reason="changed mind")
        done = ok(self.svc, "get_order", order_id=order["id"])
        self.assertEqual(done["status"], "refunded")
        self.assertEqual(done["refunded_cents"], order["total_cents"])
        product = ok(self.svc, "get_product", sku="MUG-1")
        self.assertEqual((product["on_hand"], product["reserved"]), (50, 0))
        self.assertEqual(self.svc.gateway.refunds[-1]["amount_cents"], order["total_cents"])

    def test_shipped_and_delivered_orders_are_refunded_without_touching_stock(self):
        shipped = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        ok(self.svc, "ship_order", order_id=shipped["id"])
        ok(self.svc, "refund_order", order_id=shipped["id"])
        delivered = deliver(self.svc, self.bob["id"], [("TEE-1", 1)])
        ok(self.svc, "refund_order", order_id=delivered["id"])
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["on_hand"], 48)
        self.assertEqual(ok(self.svc, "get_product", sku="TEE-1")["on_hand"], 19)

    def test_unpaid_orders_and_second_refunds_are_refused(self):
        placed = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.assertEqual(call(self.svc, "refund_order", order_id=placed["id"])["error"]["code"], "bad_state")
        paid = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        ok(self.svc, "refund_order", order_id=paid["id"])
        self.assertEqual(call(self.svc, "refund_order", order_id=paid["id"])["error"]["message"], f"order {paid['id']} cannot be refunded while it is refunded")

    def test_refund_records_and_listing(self):
        one = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        two = place_and_pay(self.svc, self.bob["id"], [("TEE-1", 1)])
        ok(self.svc, "refund_order", order_id=one["id"], reason="late")
        ok(self.svc, "refund_order", order_id=two["id"])
        refunds = ok(self.svc, "list_refunds")
        self.assertEqual([r["order_id"] for r in refunds], [one["id"], two["id"]])
        self.assertEqual(refunds[0]["reason"], "late")
        self.assertEqual(len(ok(self.svc, "list_refunds", order_id=two["id"])), 1)

    def test_summary_and_ledger_see_the_refund(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        ok(self.svc, "refund_order", order_id=order["id"])
        summary = ok(self.svc, "sales_summary")
        self.assertEqual((summary["orders"], summary["refunded_cents"]), (0, order["total_cents"]))
        self.assertEqual(ok(self.svc, "ledger")["balance_cents"], 0)

    def test_integrity_check_is_clean_after_refunds(self):
        paid = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        ok(self.svc, "refund_order", order_id=paid["id"])
        deliver(self.svc, self.bob["id"], [("TEE-1", 1)])
        self.assertEqual(ok(self.svc, "check_integrity"), {"problems": []})


if __name__ == "__main__":
    unittest.main()
