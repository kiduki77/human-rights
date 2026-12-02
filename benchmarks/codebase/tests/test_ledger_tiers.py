import unittest

from ordersvc import customers, history, inventory, ledger, orders, refunds, reports, tiers
from ordersvc.clock import DAY

from tests.support import call, make_service, ok, place_and_pay, seed_shop


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_payments_add_and_refunds_subtract(self):
        one = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 2)])
        self.svc.clock.advance(DAY)
        two = place_and_pay(self.svc, self.bob["id"], [("TEE-1", 1)])
        refunds.refund_order(self.svc, one["id"])
        self.assertEqual(ledger.balance(self.svc), two["total_cents"])
        rows = ledger.running(self.svc)
        self.assertEqual([r["kind"] for r in rows], ["payment", "payment", "refund"])
        self.assertEqual(rows[-1]["balance_cents"], two["total_cents"])

    def test_by_day_and_for_order(self):
        one = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.svc.clock.advance(2 * DAY)
        place_and_pay(self.svc, self.ada["id"], [("TEE-1", 1)])
        days = ledger.by_day(self.svc)
        self.assertEqual(len(days), 2)
        self.assertEqual(len(ledger.for_order(self.svc, one["id"])), 1)

    def test_handler(self):
        place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        result = ok(self.svc, "ledger")
        self.assertEqual(len(result["entries"]), 1)


class HistoryTests(unittest.TestCase):
    def test_stock_history_levels(self):
        svc = make_service()
        ada, _ = seed_shop(svc)
        inventory.receive_stock(svc, "MUG-1", 10)
        order = place_and_pay(svc, ada["id"], [("MUG-1", 4)])
        orders.ship_order(svc, order["id"])
        inventory.write_off(svc, "MUG-1", 1, "broken")
        moves = history.stock_history(svc, "MUG-1")
        changes = [(m["action"], m["change"], m["on_hand"]) for m in moves]
        self.assertEqual(
            changes,
            [
                ("inventory.received", 10, 60),
                ("inventory.reserved", 0, 60),
                ("inventory.shipped", -4, 56),
                ("inventory.written_off", -1, 55),
            ],
        )
        self.assertEqual(moves[-1]["on_hand"], inventory.get_by_sku(svc, "MUG-1")["on_hand"])

    def test_unknown_sku_through_handler(self):
        self.assertEqual(call(make_service(), "stock_history", sku="NOPE")["error"]["code"], "not_found")


class TierTests(unittest.TestCase):
    def test_tier_for_spend_boundaries(self):
        self.assertEqual(tiers.tier_for_spend(19_999), "standard")
        self.assertEqual(tiers.tier_for_spend(20_000), "silver")
        self.assertEqual(tiers.tier_for_spend(100_000), "gold")

    def test_recommend_only_upgrades(self):
        svc = make_service()
        ada, bob = seed_shop(svc)
        place_and_pay(svc, ada["id"], [("TEE-1", 12)])  # 24000 before tax
        place_and_pay(svc, bob["id"], [("MUG-1", 1)])
        found = tiers.recommend(svc)
        self.assertEqual([(f["customer_id"], f["to"]) for f in found], [(ada["id"], "silver")])
        tiers.apply_recommendations(svc)
        self.assertEqual(customers.get_customer(svc, ada["id"])["tier"], "silver")
        self.assertEqual(customers.get_customer(svc, bob["id"])["tier"], "gold")
        self.assertEqual(tiers.recommend(svc), [])


class MoreReportTests(unittest.TestCase):
    def test_top_products_and_daily_sales(self):
        svc = make_service()
        ada, bob = seed_shop(svc)
        place_and_pay(svc, ada["id"], [("MUG-1", 2), ("PEN-1", 5)])
        place_and_pay(svc, bob["id"], [("PEN-1", 1), ("TEE-1", 6)])
        top = reports.top_products(svc, limit=2)
        self.assertEqual(top, [{"sku": "PEN-1", "units": 6}, {"sku": "TEE-1", "units": 6}])
        self.assertEqual(len(reports.daily_sales(svc)), 1)


if __name__ == "__main__":
    unittest.main()
