"""Intent t5-order-lines: order lines are rewritten too, and reservations still add up.

Entry points relied on: ``ordersvc.migrations.normalize_skus(path)``, then ``Service.open`` and the
``check_integrity`` command (it compares reserved stock per product with the lines of open orders).
"""

import tempfile
import unittest

from ordersvc.migrations import normalize_skus
from ordersvc.service import Service

from hidden_tests.legacy import build_store, read_json
from hidden_tests.support import call, ok


class OrderLineTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = build_store(self.folder.name)

    def test_the_data_is_consistent_before_the_migration(self):
        problems = ok(Service.open(self.path), "check_integrity")["problems"]
        self.assertEqual(problems, [])  # consistent while both sides are equally messy

    def test_every_line_uses_a_normalized_sku_of_an_existing_product(self):
        normalize_skus(self.path)
        data = read_json(self.path)
        product_skus = {p["sku"] for p in data["products"].values()}
        line_skus = {line["sku"] for order in data["orders"].values() for line in order["lines"]}
        self.assertEqual(line_skus, {"MUG-1", "TEE-1", "PEN-1"})
        self.assertLessEqual(line_skus, product_skus)

    def test_reservations_still_match_the_open_orders(self):
        normalize_skus(self.path)
        svc = Service.open(self.path)
        self.assertEqual(ok(svc, "check_integrity"), {"problems": []})

    def test_an_open_order_can_still_be_cancelled_and_releases_its_stock(self):
        normalize_skus(self.path)
        svc = Service.open(self.path)
        open_order = [o for o in ok(svc, "list_orders", status="placed")][0]
        ok(svc, "cancel_order", order_id=open_order["id"])
        self.assertEqual(ok(svc, "get_product", sku="MUG-1")["reserved"], 0)
        self.assertEqual(call(svc, "check_integrity")["result"], {"problems": []})


if __name__ == "__main__":
    unittest.main()
