"""Existing behaviour around products and SKUs that must not change.

Entry points relied on: the product, stock and order commands through ``handlers.handle``, and the
store file round trip through ``Service.open``.
"""

import os
import tempfile
import unittest

from ordersvc.service import Service

from hidden_tests.support import call, make_service, ok, place, place_and_pay, seed_shop


class SkuRegressionTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_canonical_skus_work_as_before(self):
        product = ok(self.svc, "get_product", sku="MUG-1")
        self.assertEqual((product["sku"], product["price_cents"], product["on_hand"], product["reserved"]), ("MUG-1", 1250, 50, 0))
        self.assertEqual(call(self.svc, "get_product", sku="NOPE")["error"], {"code": "not_found", "message": "product NOPE not found"})

    def test_duplicate_and_invalid_products(self):
        self.assertEqual(call(self.svc, "create_product", sku="MUG-1", name="again", price_cents=100)["error"]["code"], "conflict")
        self.assertEqual(call(self.svc, "create_product", sku="", name="x", price_cents=100)["error"]["code"], "invalid")
        self.assertEqual(call(self.svc, "create_product", sku="X-1", name="x", price_cents=0)["error"]["code"], "invalid")

    def test_stock_operations(self):
        ok(self.svc, "receive_stock", sku="MUG-1", quantity=5)
        ok(self.svc, "write_off", sku="MUG-1", quantity=2, reason="dropped")
        self.assertEqual(ok(self.svc, "get_product", sku="MUG-1")["on_hand"], 53)
        self.assertEqual(call(self.svc, "write_off", sku="MUG-1", quantity=999, reason="x")["error"]["code"], "out_of_stock")

    def test_order_lines_keep_the_product_sku_and_merge(self):
        order = ok(self.svc, "create_order", customer_id=self.ada["id"])
        ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=1)
        merged = ok(self.svc, "add_line", order_id=order["id"], sku="MUG-1", quantity=2)
        self.assertEqual([(l["sku"], l["quantity"]) for l in merged["lines"]], [("MUG-1", 3)])
        self.assertEqual(call(self.svc, "remove_line", order_id=order["id"], sku="TEE-1")["error"]["message"], f"order {order['id']} has no line for TEE-1")

    def test_reservation_and_shipping_flow(self):
        order = place_and_pay(self.svc, self.bob["id"], [("TEE-1", 2)])
        self.assertEqual(ok(self.svc, "get_product", sku="TEE-1")["reserved"], 2)
        ok(self.svc, "ship_order", order_id=order["id"])
        product = ok(self.svc, "get_product", sku="TEE-1")
        self.assertEqual((product["on_hand"], product["reserved"]), (18, 0))
        self.assertEqual(ok(self.svc, "check_integrity"), {"problems": []})

    def test_product_listing_export_and_import(self):
        self.assertEqual([p["sku"] for p in ok(self.svc, "list_products")], ["MUG-1", "TEE-1", "PEN-1"])
        csv_text = ok(self.svc, "export_csv", kind="products")["csv"]
        self.assertTrue(csv_text.startswith("sku,name,price,on_hand\nMUG-1,Mug,12.50,50\n"))
        report = ok(self.svc, "import_products", csv="sku,name,price,on_hand\nNEW-1,New,1.00,2\nMUG-1,Dup,1.00,1\n")
        self.assertEqual(report["created"], ["NEW-1"])
        self.assertEqual(len(report["skipped"]), 1)

    def test_store_file_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shop.json")
            svc = Service.open(path)
            ok(svc, "create_product", sku="ABC-9", name="Thing", price_cents=500, on_hand=4)
            self.assertEqual(ok(Service.open(path), "get_product", sku="ABC-9")["on_hand"], 4)

    def test_low_stock_report_and_history_use_skus_as_stored(self):
        place(self.svc, self.ada["id"], [("TEE-1", 19)])
        rows = ok(self.svc, "low_stock_report", threshold=1)
        self.assertEqual([r["sku"] for r in rows], ["TEE-1"])
        self.assertEqual(ok(self.svc, "stock_history", sku="TEE-1")[0]["action"], "inventory.reserved")


if __name__ == "__main__":
    unittest.main()
