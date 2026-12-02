"""Stated behaviour of T6: a line of 10 or more units gets 10% off that line.

Entry points relied on: the existing ``create_order``, ``add_line``, ``place_order`` and ``get_order``
commands through ``handlers.handle``; the order fields ``subtotal_cents``, ``discount_cents``,
``tax_cents``, ``shipping_cents`` and ``total_cents``. Only standard-tier customers are used here, so
no tier discount is involved.
"""

import unittest

from hidden_tests.support import add_product, make_service, ok, place, seed_shop


def amounts(order):
    return {k: order[k] for k in ("subtotal_cents", "discount_cents", "tax_cents", "shipping_cents", "total_cents")}


class BulkDiscountTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)
        add_product(self.svc, "BULK", 500)
        add_product(self.svc, "ONE", 300)

    def test_ten_units_get_ten_percent_off_that_line_only(self):
        order = place(self.svc, self.ada["id"], [("BULK", 10), ("ONE", 1)])
        # Subtotal 5300, bulk discount 500, tax on 4800 is 396, shipping 500.
        self.assertEqual(
            amounts(order),
            {"subtotal_cents": 5300, "discount_cents": 500, "tax_cents": 396, "shipping_cents": 500, "total_cents": 5696},
        )

    def test_nine_units_get_nothing(self):
        order = place(self.svc, self.ada["id"], [("BULK", 9), ("ONE", 1)])
        self.assertEqual(order["discount_cents"], 0)
        self.assertEqual(order["subtotal_cents"], 4800)

    def test_more_than_ten_units_qualify(self):
        order = place(self.svc, self.ada["id"], [("BULK", 11)])
        self.assertEqual(order["discount_cents"], 550)
        order = place(self.svc, self.ada["id"], [("BULK", 20)])
        self.assertEqual(order["discount_cents"], 1000)

    def test_only_qualifying_lines_are_discounted(self):
        add_product(self.svc, "TWO", 1000)
        order = place(self.svc, self.ada["id"], [("BULK", 10), ("TWO", 5), ("ONE", 9)])
        self.assertEqual(order["discount_cents"], 500)

    def test_two_qualifying_lines_both_get_their_discount(self):
        add_product(self.svc, "TWO", 1000)
        order = place(self.svc, self.ada["id"], [("BULK", 10), ("TWO", 10)])
        self.assertEqual(order["discount_cents"], 500 + 1000)

    def test_quantity_is_per_line_not_per_order(self):
        add_product(self.svc, "TWO", 1000)
        order = place(self.svc, self.ada["id"], [("BULK", 6), ("TWO", 6)])
        self.assertEqual(order["discount_cents"], 0)

    def test_the_draft_already_shows_the_discount_and_placing_keeps_it(self):
        draft = ok(self.svc, "create_order", customer_id=self.ada["id"])
        shown = ok(self.svc, "add_line", order_id=draft["id"], sku="BULK", quantity=10)
        self.assertEqual(shown["discount_cents"], 500)
        placed = ok(self.svc, "place_order", order_id=draft["id"])
        self.assertEqual(placed["discount_cents"], 500)
        self.assertEqual(ok(self.svc, "get_order", order_id=draft["id"])["total_cents"], placed["total_cents"])

    def test_adding_units_to_reach_ten_qualifies_the_line(self):
        draft = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=draft["id"], sku="BULK", quantity=6)
        shown = ok(self.svc, "add_line", order_id=draft["id"], sku="BULK", quantity=4)
        self.assertEqual(shown["discount_cents"], 500)

    def test_stock_is_reserved_in_full(self):
        place(self.svc, self.ada["id"], [("BULK", 12)])
        self.assertEqual(ok(self.svc, "get_product", sku="BULK")["reserved"], 12)

    def test_the_total_adds_up(self):
        order = place(self.svc, self.ada["id"], [("BULK", 14), ("ONE", 2)])
        self.assertEqual(
            order["total_cents"],
            order["subtotal_cents"] - order["discount_cents"] + order["tax_cents"] + order["shipping_cents"],
        )


if __name__ == "__main__":
    unittest.main()
