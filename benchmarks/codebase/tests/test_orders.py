import unittest

from ordersvc import inventory, orders
from ordersvc.errors import NotFoundError, StateError, StockError, ValidationError

from tests.support import call, make_service, ok, place, place_and_pay, seed_shop


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_new_order_is_an_empty_draft(self):
        order = orders.create_order(self.svc, self.ada["id"])
        self.assertEqual(order["status"], "draft")
        self.assertEqual(order["lines"], [])
        self.assertEqual(order["total_cents"], 0)
        with self.assertRaises(NotFoundError):
            orders.create_order(self.svc, 999)

    def test_add_line_snapshots_price_and_merges_same_sku(self):
        order = orders.create_order(self.svc, self.ada["id"])
        orders.add_line(self.svc, order["id"], "MUG-1", 2)
        inventory.set_price(self.svc, "MUG-1", 9999)
        orders.add_line(self.svc, order["id"], "MUG-1", 1)
        self.assertEqual(len(order["lines"]), 1)
        self.assertEqual(order["lines"][0]["quantity"], 3)
        self.assertEqual(order["lines"][0]["unit_price_cents"], 1250)
        self.assertEqual(order["subtotal_cents"], 3750)

    def test_add_line_validation(self):
        order = orders.create_order(self.svc, self.ada["id"])
        with self.assertRaises(ValidationError):
            orders.add_line(self.svc, order["id"], "MUG-1", 0)
        with self.assertRaises(NotFoundError):
            orders.add_line(self.svc, order["id"], "NOPE", 1)
        inventory.deactivate(self.svc, "PEN-1")
        with self.assertRaises(StateError):
            orders.add_line(self.svc, order["id"], "PEN-1", 1)

    def test_remove_line(self):
        order = orders.create_order(self.svc, self.ada["id"])
        orders.add_line(self.svc, order["id"], "MUG-1", 1)
        orders.add_line(self.svc, order["id"], "TEE-1", 1)
        orders.remove_line(self.svc, order["id"], "MUG-1")
        self.assertEqual([l["sku"] for l in order["lines"]], ["TEE-1"])
        with self.assertRaises(NotFoundError):
            orders.remove_line(self.svc, order["id"], "MUG-1")

    def test_place_reserves_stock_and_prices_by_tier(self):
        order = place(self.svc, self.bob["id"], [("MUG-1", 2), ("TEE-1", 1)])
        self.assertEqual(order["status"], "placed")
        self.assertEqual(order["placed_at"], self.svc.now())
        self.assertEqual(order["subtotal_cents"], 4500)
        self.assertEqual(order["discount_cents"], 225)
        self.assertEqual(inventory.get_by_sku(self.svc, "MUG-1")["reserved"], 2)

    def test_place_empty_order_fails(self):
        order = orders.create_order(self.svc, self.ada["id"])
        with self.assertRaises(ValidationError):
            orders.place_order(self.svc, order["id"])

    def test_place_is_all_or_nothing_when_stock_is_short(self):
        order = orders.create_order(self.svc, self.ada["id"])
        orders.add_line(self.svc, order["id"], "MUG-1", 5)
        orders.add_line(self.svc, order["id"], "TEE-1", 21)
        with self.assertRaises(StockError):
            orders.place_order(self.svc, order["id"])
        self.assertEqual(inventory.get_by_sku(self.svc, "MUG-1")["reserved"], 0)
        self.assertEqual(order["status"], "draft")

    def test_placed_order_cannot_be_edited_or_placed_again(self):
        order = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        with self.assertRaises(StateError):
            orders.add_line(self.svc, order["id"], "MUG-1", 1)
        with self.assertRaises(StateError):
            orders.place_order(self.svc, order["id"])

    def test_cancel_placed_releases_stock(self):
        order = place(self.svc, self.ada["id"], [("MUG-1", 3)])
        orders.cancel_order(self.svc, order["id"])
        self.assertEqual(order["status"], "cancelled")
        self.assertEqual(order["cancelled_at"], self.svc.now())
        self.assertEqual(inventory.get_by_sku(self.svc, "MUG-1")["reserved"], 0)

    def test_cancel_draft_and_cannot_cancel_paid(self):
        draft = orders.create_order(self.svc, self.ada["id"])
        orders.cancel_order(self.svc, draft["id"])
        paid = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        with self.assertRaises(StateError):
            orders.cancel_order(self.svc, paid["id"])

    def test_ship_needs_payment_and_moves_stock(self):
        order = place(self.svc, self.ada["id"], [("MUG-1", 2)])
        with self.assertRaises(StateError) as caught:
            orders.ship_order(self.svc, order["id"])
        self.assertEqual(caught.exception.code, "bad_state")
        ok(self.svc, "pay_order", order_id=order["id"])
        orders.ship_order(self.svc, order["id"])
        product = inventory.get_by_sku(self.svc, "MUG-1")
        self.assertEqual((product["on_hand"], product["reserved"]), (48, 0))
        self.assertEqual(order["shipped_at"], self.svc.now())

    def test_deliver_only_after_ship(self):
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        with self.assertRaises(StateError):
            orders.deliver_order(self.svc, order["id"])
        orders.ship_order(self.svc, order["id"])
        self.svc.clock.advance(3600)
        orders.deliver_order(self.svc, order["id"])
        self.assertEqual(order["status"], "delivered")
        self.assertEqual(order["delivered_at"], self.svc.now())

    def test_list_filters(self):
        first = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        place(self.svc, self.bob["id"], [("MUG-1", 1)])
        orders.cancel_order(self.svc, first["id"])
        self.assertEqual(len(orders.list_orders(self.svc)), 2)
        self.assertEqual(len(orders.list_orders(self.svc, customer_id=self.bob["id"])), 1)
        self.assertEqual(len(orders.list_orders(self.svc, status="cancelled")), 1)

    def test_handler_reports_missing_order(self):
        response = call(self.svc, "get_order", order_id=404)
        self.assertEqual(response["error"]["code"], "not_found")


if __name__ == "__main__":
    unittest.main()
