import unittest

from ordersvc import inventory, orders, payments, refunds
from ordersvc.errors import NotFoundError, PaymentError, StateError

from tests.support import call, make_service, ok, place, place_and_pay, seed_shop


class PaymentTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_pay_captures_the_order_total(self):
        order = place(self.svc, self.ada["id"], [("MUG-1", 2)])
        payment = payments.pay_order(self.svc, order["id"])
        self.assertEqual(payment["amount_cents"], order["total_cents"])
        self.assertEqual(order["status"], "paid")
        self.assertEqual(order["paid_at"], self.svc.now())
        self.assertEqual(self.svc.gateway.charges[0]["amount_cents"], order["total_cents"])

    def test_declined_card_leaves_order_placed(self):
        order = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        with self.assertRaises(PaymentError):
            payments.pay_order(self.svc, order["id"], token="tok_decline")
        self.assertEqual(order["status"], "placed")
        self.assertEqual(self.svc.store.collection("payments"), {})

    def test_cannot_pay_twice_or_pay_a_draft(self):
        draft = ok(self.svc, "create_order", customer_id=self.ada["id"])
        with self.assertRaises(StateError):
            payments.pay_order(self.svc, draft["id"])
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        with self.assertRaises(StateError):
            payments.pay_order(self.svc, order["id"])

    def test_payment_lookup(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.assertEqual(payments.payment_for_order(self.svc, order["id"])["order_id"], order["id"])
        with self.assertRaises(NotFoundError):
            payments.payment_for_order(self.svc, 999)


class RefundTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_refund_paid_order_returns_everything_and_frees_reservation(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        refund = refunds.refund_order(self.svc, order["id"], reason="changed mind")
        self.assertEqual(refund["amount_cents"], order["total_cents"])
        self.assertEqual(order["status"], "refunded")
        self.assertEqual(order["refunded_cents"], order["total_cents"])
        product = inventory.get_by_sku(self.svc, "MUG-1")
        self.assertEqual((product["on_hand"], product["reserved"]), (50, 0))
        self.assertEqual(self.svc.gateway.refunds[0]["amount_cents"], order["total_cents"])

    def test_refund_after_shipping_leaves_stock_alone(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        orders.ship_order(self.svc, order["id"])
        refunds.refund_order(self.svc, order["id"])
        product = inventory.get_by_sku(self.svc, "MUG-1")
        self.assertEqual(product["on_hand"], 48)

    def test_cannot_refund_unpaid_or_twice(self):
        placed = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        with self.assertRaises(StateError):
            refunds.refund_order(self.svc, placed["id"])
        paid = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        refunds.refund_order(self.svc, paid["id"])
        with self.assertRaises(StateError):
            refunds.refund_order(self.svc, paid["id"])

    def test_list_refunds(self):
        one = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        two = place_and_pay(self.svc, self.bob["id"], [("TEE-1", 1)])
        refunds.refund_order(self.svc, one["id"])
        refunds.refund_order(self.svc, two["id"])
        self.assertEqual(len(refunds.list_refunds(self.svc)), 2)
        self.assertEqual(len(refunds.list_refunds(self.svc, two["id"])), 1)

    def test_refund_queues_a_message(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        refunds.refund_order(self.svc, order["id"])
        kinds = [m["kind"] for m in ok(self.svc, "pending_messages")]
        self.assertIn("order_refunded", kinds)

    def test_handler_error_codes(self):
        response = call(self.svc, "refund_order", order_id=1)
        self.assertEqual(response["error"]["code"], "not_found")


if __name__ == "__main__":
    unittest.main()
