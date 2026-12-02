import json
import os
import tempfile
import unittest

from ordersvc.service import Service
from ordersvc.store import SCHEMA_VERSION, Store

from tests.support import call, ok


class StoreTests(unittest.TestCase):
    def test_empty_store_has_all_collections(self):
        store = Store(None)
        for name in ("customers", "products", "orders", "payments", "refunds"):
            self.assertEqual(store.collection(name), {})
        self.assertEqual(store.data["schema_version"], SCHEMA_VERSION)

    def test_next_id_counts_per_kind(self):
        store = Store(None)
        self.assertEqual(store.next_id("order"), 1)
        self.assertEqual(store.next_id("order"), 2)
        self.assertEqual(store.next_id("customer"), 1)

    def test_put_and_get_use_string_keys(self):
        store = Store(None)
        store.put("customers", {"id": 7, "name": "x"})
        self.assertEqual(store.get("customers", 7)["name"], "x")
        self.assertEqual(store.get("customers", "7")["name"], "x")
        self.assertIsNone(store.get("customers", 8))

    def test_save_and_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shop.json")
            svc = Service.open(path)
            ok(svc, "create_customer", name="Ada", email="ada@example.com")
            reopened = Service.open(path)
            self.assertEqual(ok(reopened, "get_customer", customer_id=1)["name"], "Ada")
            self.assertFalse(os.path.exists(path + ".tmp"))

    def test_failed_command_is_not_saved_and_rolls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shop.json")
            svc = Service.open(path)
            ok(svc, "create_customer", name="Ada", email="ada@example.com")
            before = json.dumps(svc.store.data, sort_keys=True)
            response = call(svc, "create_customer", name="Ada again", email="ada@example.com")
            self.assertFalse(response["ok"])
            self.assertEqual(json.dumps(svc.store.data, sort_keys=True), before)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(len(json.load(handle)["customers"]), 1)

    def test_snapshot_is_independent(self):
        store = Store(None)
        snapshot = store.snapshot()
        store.next_id("order")
        self.assertEqual(snapshot["counters"], {})
        store.restore(snapshot)
        self.assertEqual(store.next_id("order"), 1)


if __name__ == "__main__":
    unittest.main()
