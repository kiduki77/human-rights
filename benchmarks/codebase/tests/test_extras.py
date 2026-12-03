"""Importer, exports, invoices, notifications, search and maintenance."""

import unittest

from ordersvc import exports, importer, inventory, invoices, maintenance, notifications, orders, search
from ordersvc.clock import DAY
from ordersvc.errors import NotFoundError, StateError

from tests.support import make_service, ok, place, place_and_pay, seed_shop


class ImporterTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()

    def test_import_reports_created_and_skipped_rows(self):
        text = "sku,name,price,on_hand\nA-1,Alpha,1.50,3\nB-1,Beta,oops,1\nA-1,Dup,2.00,1\nC-1,Gamma,10,x\n"
        report = importer.import_products(self.svc, text)
        self.assertEqual(report["created"], ["A-1"])
        self.assertEqual([row["line"] for row in report["skipped"]], [3, 4, 5])
        self.assertEqual(inventory.get_by_sku(self.svc, "A-1")["price_cents"], 150)

    def test_missing_columns_import_nothing(self):
        report = importer.import_products(self.svc, "sku,name\nA,B\n")
        self.assertEqual(report["missing_columns"], ["price"])
        self.assertEqual(inventory.list_products(self.svc), [])

    def test_export_round_trip(self):
        importer.import_products(self.svc, "sku,name,price,on_hand\nA-1,Alpha,1.50,3\n")
        self.assertEqual(importer.export_products(self.svc), "sku,name,price,on_hand\nA-1,Alpha,1.50,3\n")


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_orders_csv_skips_drafts(self):
        ok(self.svc, "create_order", customer_id=self.ada["id"])
        order = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        rows = exports.orders_csv(self.svc).splitlines()
        self.assertEqual(rows[0], ",".join(exports.ORDER_COLUMNS))
        self.assertEqual(len(rows), 2)
        self.assertIn(f"{order['id']},{self.ada['id']},paid", rows[1])

    def test_other_exports_have_headers(self):
        self.assertTrue(exports.refunds_csv(self.svc).startswith("refund_id,"))
        self.assertIn("ada@example.com", exports.customers_csv(self.svc))

    def test_export_handler_rejects_unknown_kind(self):
        from tests.support import call

        self.assertEqual(call(self.svc, "export_csv", kind="stars")["error"]["code"], "invalid")


class InvoiceTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_invoice_lists_lines_and_totals(self):
        order = place(self.svc, self.bob["id"], [("MUG-1", 2)])
        text = invoices.render_invoice(self.svc, order["id"])
        self.assertIn("2 x Mug", text)
        self.assertIn("Discount", text)
        self.assertIn("Total", text)
        self.assertTrue(text.endswith("\n"))

    def test_invoice_not_available_for_drafts_or_cancelled(self):
        draft = ok(self.svc, "create_order", customer_id=self.ada["id"])
        with self.assertRaises(StateError):
            invoices.render_invoice(self.svc, draft["id"])
        with self.assertRaises(NotFoundError):
            invoices.render_invoice(self.svc, 404)


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_placing_queues_a_confirmation(self):
        order = place(self.svc, self.ada["id"], [("MUG-1", 1)])
        message = notifications.pending(self.svc)[0]
        self.assertEqual(message["to"], "ada@example.com")
        self.assertEqual(message["subject"], f"Order {order['id']} received")

    def test_mark_sent(self):
        place(self.svc, self.ada["id"], [("MUG-1", 1)])
        message = notifications.pending(self.svc)[0]
        notifications.mark_sent(self.svc, message["id"])
        self.assertEqual(notifications.pending(self.svc), [])
        with self.assertRaises(StateError):
            notifications.mark_sent(self.svc, message["id"])
        with self.assertRaises(NotFoundError):
            notifications.mark_sent(self.svc, 999)

    def test_cancelling_a_draft_sends_nothing(self):
        draft = ok(self.svc, "create_order", customer_id=self.ada["id"])
        orders.cancel_order(self.svc, draft["id"])
        self.assertEqual(notifications.pending(self.svc), [])


class SearchTests(unittest.TestCase):
    def test_search_matches_name_email_sku(self):
        svc = make_service()
        ada, bob = seed_shop(svc)
        place(svc, ada["id"], [("MUG-1", 1)])
        self.assertEqual([c["name"] for c in search.find_customers(svc, "ADA")], ["Ada"])
        self.assertEqual([p["sku"] for p in search.find_products(svc, "mug")], ["MUG-1"])
        self.assertEqual(len(search.find_orders_for(svc, "example.com")), 1)
        self.assertEqual(search.find_customers(svc, "  "), [])


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_purge_removes_only_old_drafts(self):
        old = ok(self.svc, "create_order", customer_id=self.ada["id"])
        self.svc.clock.advance(31 * DAY)
        fresh = ok(self.svc, "create_order", customer_id=self.ada["id"])
        removed = maintenance.purge_stale_drafts(self.svc)
        self.assertEqual(removed, [old["id"]])
        self.assertEqual([o["id"] for o in orders.list_orders(self.svc)], [fresh["id"]])

    def test_integrity_is_clean_after_normal_use(self):
        place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        place(self.svc, self.bob["id"], [("TEE-1", 1)])
        self.assertEqual(maintenance.check_integrity(self.svc), [])

    def test_integrity_finds_drift(self):
        place(self.svc, self.ada["id"], [("MUG-1", 2)])
        inventory.get_by_sku(self.svc, "MUG-1")["reserved"] = 5
        problems = maintenance.check_integrity(self.svc)
        self.assertEqual(problems, ["product MUG-1 reserves 5 but orders hold 2"])


if __name__ == "__main__":
    unittest.main()
