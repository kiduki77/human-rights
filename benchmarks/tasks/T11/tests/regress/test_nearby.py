"""Nearby behaviour that must not change: amounts that come out whole stay as they are, the new money
commands keep their checks, and the refund paths still add up.

Entry points relied on: the order, payment, refund, product and ``loyalty_rewards`` commands through
``handlers.handle``, and ``pricing.price_order(lines, tier)``.
"""

import unittest

from ordersvc import pricing

from hidden_tests.support import call, draft, make_service, ok, place, place_and_pay, seed_shop


def lines(*pairs):
    return [{"sku": f"S{i}", "name": f"S{i}", "quantity": q, "unit_price_cents": p} for i, (q, p) in enumerate(pairs)]


class WholeAmountsTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_order_prices_that_were_already_right(self):
        self.assertEqual(
            pricing.price_order(lines((2, 2000)), "standard"),
            {"subtotal_cents": 4000, "discount_cents": 0, "tax_cents": 330, "shipping_cents": 500, "total_cents": 4830},
        )
        gold = pricing.price_order(lines((1, 4000)), "gold")
        self.assertEqual((gold["discount_cents"], gold["tax_cents"], gold["total_cents"]), (200, 314, 4614))
        silver = pricing.price_order(lines((1, 1275)), "silver")
        self.assertEqual(silver["discount_cents"], 26)
        self.assertEqual(pricing.price_order(lines((1, 10_000)), "gold")["shipping_cents"], 0)
        self.assertEqual(pricing.price_order([], "gold")["total_cents"], 0)

    def test_bob_two_mugs_and_a_t_shirt(self):
        order = draft(self.svc, self.bob["id"], [("MUG-1", 2), ("TEE-1", 1)])
        self.assertEqual((order["subtotal_cents"], order["discount_cents"]), (4500, 225))

    def test_raise_prices_whole_amounts_and_checks(self):
        ok(self.svc, "deactivate_product", sku="PEN-1")
        changed = ok(self.svc, "raise_prices", bps=500)
        self.assertEqual([p["sku"] for p in changed], ["MUG-1", "TEE-1"])
        self.assertEqual(ok(self.svc, "get_product", sku="TEE-1")["price_cents"], 2100)
        self.assertEqual(ok(self.svc, "get_product", sku="PEN-1")["price_cents"], 199)
        self.assertEqual(call(self.svc, "raise_prices", bps=0)["error"]["code"], "invalid")
        self.assertEqual(call(self.svc, "raise_prices", bps=-100)["error"]["code"], "invalid")

    def test_goodwill_refund_whole_amount_and_checks(self):
        order = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        refund = ok(self.svc, "goodwill_refund", order_id=order["id"], percent=10, reason="late")
        self.assertEqual(refund["amount_cents"], 483)
        order = ok(self.svc, "get_order", order_id=order["id"])
        self.assertEqual((order["status"], order["refunded_cents"]), ("paid", 483))
        self.assertEqual(call(self.svc, "goodwill_refund", order_id=order["id"], percent=0)["error"]["code"], "invalid")
        self.assertEqual(call(self.svc, "goodwill_refund", order_id=order["id"], percent=100)["error"]["code"], "invalid")
        placed = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.assertEqual(call(self.svc, "goodwill_refund", order_id=placed["id"], percent=10)["error"]["code"], "bad_state")

    def test_full_refund_after_a_goodwill_refund_returns_the_rest(self):
        order = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        ok(self.svc, "goodwill_refund", order_id=order["id"], percent=10)
        refund = ok(self.svc, "refund_order", order_id=order["id"])
        self.assertEqual(refund["amount_cents"], 4830 - 483)
        self.assertEqual(ok(self.svc, "get_order", order_id=order["id"])["refunded_cents"], 4830)

    def test_loyalty_rewards_whole_amounts(self):
        place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        place_and_pay(self.svc, self.bob["id"], [("TEE-1", 2)])  # 4614
        rows = {row["customer_id"]: row for row in ok(self.svc, "loyalty_rewards")}
        self.assertEqual((rows[self.ada["id"]]["spent_cents"], rows[self.ada["id"]]["reward_cents"]), (4830, 0))
        self.assertEqual((rows[self.bob["id"]]["spent_cents"], rows[self.bob["id"]]["reward_cents"]), (4614, 92))


if __name__ == "__main__":
    unittest.main()
