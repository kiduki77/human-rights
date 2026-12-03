"""Regress: what sits next to the money formatting and must not change.

Entry points relied on: the ``render_invoice``, ``pending_messages``, ``export_csv`` and
``import_products`` commands and the documented order commands. The product export is the
inverse of the import, so its price column stays a plain decimal (1.50) that the import reads back.
"""

import unittest

from hidden_tests.support import call, export_rows, invoice_lines, make_service, ok, place, place_and_pay, seed_shop

WIDTH = 48


class InvoiceLayoutTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_header_rows_and_width(self):
        order = place(self.svc, self.bob["id"], [("MUG-1", 2), ("PEN-1", 1)])
        lines = invoice_lines(self.svc, order["id"])
        self.assertEqual(lines[0], f"INVOICE for order {order['id']}")
        self.assertEqual(lines[1], "Customer: Bob <bob@example.com>")
        self.assertEqual(lines[2], "-" * WIDTH)
        labels = [line.split("  ")[0] for line in lines[3:]]
        self.assertEqual(labels, ["2 x Mug", "1 x Pen", "-" * WIDTH, "Subtotal", "Discount", "Tax", "Shipping", "Total"])
        self.assertTrue(all(len(line) == WIDTH for line in lines[2:]))

    def test_no_discount_row_without_a_discount(self):
        order = place(self.svc, self.ada["id"], [("TEE-1", 1)])
        self.assertFalse(any(line.startswith("Discount") for line in invoice_lines(self.svc, order["id"])))

    def test_drafts_have_no_invoice(self):
        draft = ok(self.svc, "create_order", customer_id=self.ada["id"])
        self.assertFalse(call(self.svc, "render_invoice", order_id=draft["id"])["ok"])


class MessageTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_subjects_and_bodies_without_amounts(self):
        order = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 1)])
        ok(self.svc, "ship_order", order_id=order["id"])
        ok(self.svc, "deliver_order", order_id=order["id"])
        found = [(m["kind"], m["to"], m["subject"]) for m in ok(self.svc, "pending_messages")]
        n = order["id"]
        self.assertEqual(
            found,
            [
                ("order_placed", "ada@example.com", f"Order {n} received"),
                ("order_shipped", "ada@example.com", f"Order {n} is on its way"),
                ("order_delivered", "ada@example.com", f"Order {n} was delivered"),
            ],
        )
        bodies = [m["body"] for m in ok(self.svc, "pending_messages")][1:]
        self.assertEqual(bodies, ["Your order has left our warehouse.", "We hope you enjoy it."])

    def test_cancelling_a_placed_order(self):
        order = place(self.svc, self.ada["id"], [("TEE-1", 1)])
        ok(self.svc, "cancel_order", order_id=order["id"])
        last = ok(self.svc, "pending_messages")[-1]
        self.assertEqual((last["kind"], last["body"]), ("order_cancelled", "No charge was made for this order."))


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_product_export_stays_the_inverse_of_the_import(self):
        svc = make_service()
        ok(svc, "import_products", csv="sku,name,price,on_hand\nA-1,Alpha,1.50,3\nB-1,Beta,20,1\n")
        text = ok(svc, "export_csv", kind="products")["csv"]
        self.assertEqual(text, "sku,name,price,on_hand\nA-1,Alpha,1.50,3\nB-1,Beta,20.00,1\n")
        other = make_service()
        report = ok(other, "import_products", csv=text)
        self.assertEqual(report["created"], ["A-1", "B-1"])
        self.assertEqual(ok(other, "get_product", sku="B-1")["price_cents"], 2000)

    def test_orders_export_columns_and_drafts(self):
        ok(self.svc, "create_order", customer_id=self.ada["id"])
        order = place(self.svc, self.bob["id"], [("MUG-1", 1)])
        text = ok(self.svc, "export_csv", kind="orders")["csv"]
        lines = text.splitlines()
        self.assertEqual(lines[0], "order_id,customer_id,status,placed_at,subtotal,discount,tax,shipping,total,refunded")
        self.assertEqual(len(lines), 2)
        [row] = export_rows(self.svc, "orders")
        self.assertEqual((int(row["order_id"]), int(row["customer_id"]), row["status"]), (order["id"], self.bob["id"], "placed"))

    def test_other_headers(self):
        self.assertEqual(ok(self.svc, "export_csv", kind="refunds")["csv"], "refund_id,order_id,amount,reason,created_at\n")
        self.assertTrue(ok(self.svc, "export_csv", kind="customers")["csv"].startswith("customer_id,name,email,tier,created_at\n"))


if __name__ == "__main__":
    unittest.main()
