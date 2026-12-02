import unittest

from ordersvc import audit, inventory
from ordersvc.errors import ConflictError, NotFoundError, StockError, ValidationError

from tests.support import make_service


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.mug = inventory.create_product(self.svc, "MUG-1", "Mug", 1250, on_hand=10)

    def test_create_validation(self):
        with self.assertRaises(ValidationError):
            inventory.create_product(self.svc, "", "x", 100)
        with self.assertRaises(ValidationError):
            inventory.create_product(self.svc, "A", "x", 0)
        with self.assertRaises(ValidationError):
            inventory.create_product(self.svc, "A", "x", 10.5)
        with self.assertRaises(ValidationError):
            inventory.create_product(self.svc, "A", "x", 100, on_hand=-1)
        with self.assertRaises(ConflictError):
            inventory.create_product(self.svc, "MUG-1", "again", 100)

    def test_lookup(self):
        self.assertEqual(inventory.get_by_sku(self.svc, "MUG-1")["id"], self.mug["id"])
        self.assertIsNone(inventory.find_by_sku(self.svc, "mug-1"))
        with self.assertRaises(NotFoundError):
            inventory.get_by_sku(self.svc, "NOPE")

    def test_reserve_release_ship(self):
        inventory.reserve(self.svc, "MUG-1", 4)
        self.assertEqual(inventory.available(self.mug), 6)
        inventory.release(self.svc, "MUG-1", 1)
        self.assertEqual(self.mug["reserved"], 3)
        inventory.ship(self.svc, "MUG-1", 3)
        self.assertEqual((self.mug["on_hand"], self.mug["reserved"]), (7, 0))

    def test_cannot_reserve_more_than_available(self):
        inventory.reserve(self.svc, "MUG-1", 8)
        with self.assertRaises(StockError):
            inventory.reserve(self.svc, "MUG-1", 3)
        self.assertEqual(self.mug["reserved"], 8)

    def test_cannot_release_or_ship_more_than_reserved(self):
        inventory.reserve(self.svc, "MUG-1", 2)
        with self.assertRaises(StockError):
            inventory.release(self.svc, "MUG-1", 3)
        with self.assertRaises(StockError):
            inventory.ship(self.svc, "MUG-1", 3)

    def test_quantities_must_be_positive_integers(self):
        for bad in (0, -1, 1.5, True):
            with self.assertRaises(ValidationError):
                inventory.reserve(self.svc, "MUG-1", bad)

    def test_receive_and_write_off(self):
        inventory.receive_stock(self.svc, "MUG-1", 5, note="supplier")
        self.assertEqual(self.mug["on_hand"], 15)
        inventory.reserve(self.svc, "MUG-1", 12)
        with self.assertRaises(StockError):
            inventory.write_off(self.svc, "MUG-1", 4, "dropped")
        inventory.write_off(self.svc, "MUG-1", 3, "dropped")
        self.assertEqual(self.mug["on_hand"], 12)
        actions = [e["action"] for e in audit.events(self.svc, "product", self.mug["id"])]
        self.assertIn("inventory.written_off", actions)

    def test_set_price_and_deactivate(self):
        inventory.set_price(self.svc, "MUG-1", 1300)
        self.assertEqual(self.mug["price_cents"], 1300)
        inventory.deactivate(self.svc, "MUG-1")
        self.assertEqual(inventory.list_products(self.svc, active_only=True), [])
        self.assertEqual(len(inventory.list_products(self.svc)), 1)

    def test_low_stock_is_sorted_and_skips_inactive(self):
        inventory.create_product(self.svc, "B", "b", 100, on_hand=2)
        inventory.create_product(self.svc, "A", "a", 100, on_hand=2)
        inventory.create_product(self.svc, "C", "c", 100, on_hand=1)
        inventory.create_product(self.svc, "D", "d", 100, on_hand=0)
        inventory.deactivate(self.svc, "D")
        found = [p["sku"] for p in inventory.low_stock(self.svc, 2)]
        self.assertEqual(found, ["C", "A", "B"])


if __name__ == "__main__":
    unittest.main()
