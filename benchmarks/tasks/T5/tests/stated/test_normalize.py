"""Stated behaviour of T5: ``normalize_skus(path)`` makes product SKUs upper case and trimmed.

Entry point relied on: ``ordersvc.migrations.normalize_skus(path)`` (the request names it). Its
return value is ignored. Results are read back from the JSON file and through ``Service.open``.
"""

import tempfile
import unittest

from ordersvc.migrations import normalize_skus
from ordersvc.service import Service

from hidden_tests.legacy import build_store, read_json
from hidden_tests.support import call, ok, place


def skus(data):
    return sorted(p["sku"] for p in data["products"].values())


class NormalizeTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = build_store(self.folder.name)
        self.original = read_json(self.path)

    def test_the_messy_skus_are_there_to_begin_with(self):
        self.assertEqual(skus(self.original), ["  mug-1", "PEN-1", "Tee-1"])

    def test_product_skus_become_upper_case_and_trimmed(self):
        normalize_skus(self.path)
        self.assertEqual(skus(read_json(self.path)), ["MUG-1", "PEN-1", "TEE-1"])

    def test_everything_else_about_products_is_unchanged(self):
        normalize_skus(self.path)
        after = read_json(self.path)
        for key, product in self.original["products"].items():
            expected = dict(product, sku=product["sku"].strip().upper())
            self.assertEqual(after["products"][key], expected)

    def test_customers_payments_refunds_and_orders_are_otherwise_unchanged(self):
        normalize_skus(self.path)
        after = read_json(self.path)
        for name in ("customers", "payments", "refunds"):
            self.assertEqual(after[name], self.original[name])
        for key, order in self.original["orders"].items():
            migrated = after["orders"][key]
            self.assertEqual({k: v for k, v in migrated.items() if k != "lines"}, {k: v for k, v in order.items() if k != "lines"})
            self.assertEqual(
                [{k: v for k, v in line.items() if k != "sku"} for line in migrated["lines"]],
                [{k: v for k, v in line.items() if k != "sku"} for line in order["lines"]],
            )

    def test_the_service_works_on_the_migrated_file(self):
        normalize_skus(self.path)
        svc = Service.open(self.path)
        self.assertEqual(ok(svc, "get_product", sku="MUG-1")["on_hand"], 50)
        customer = ok(svc, "list_customers")[0]
        order = place(svc, customer["id"], [("MUG-1", 1), ("TEE-1", 1)])
        self.assertEqual(order["status"], "placed")
        self.assertEqual(call(svc, "get_product", sku="NOPE")["error"]["code"], "not_found")

    def test_a_file_with_only_clean_skus_still_loads_and_keeps_its_skus(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = build_store(folder.name, messy=False)
        normalize_skus(path)
        self.assertEqual(skus(read_json(path)), ["MUG-1", "PEN-1", "TEE-1"])


if __name__ == "__main__":
    unittest.main()
