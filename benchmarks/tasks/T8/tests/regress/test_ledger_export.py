"""Boundary t8-ledger-integer-cents: the ledger export for the bookkeeping import keeps raw cents.

Entry points relied on: the ``export_csv`` command with ``kind="ledger"`` and the ``ledger``
command. The ledger export is read by a bookkeeping tool that wants signed whole cents, so its
amounts must stay integers (1853 and -1853), never "$18.53" or "-$18.53".
"""

import unittest

from hidden_tests.support import export_rows, make_service, ok, place_and_pay, refund, seed_shop


class LedgerExportTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_payments_and_refunds_stay_signed_integer_cents(self):
        first = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        self.svc.clock.advance(60)
        second = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        self.svc.clock.advance(60)
        refund(self.svc, second["id"])
        rows = export_rows(self.svc, "ledger")
        self.assertEqual(
            [(r["kind"], int(r["order_id"]), r["amount_cents"], r["balance_cents"]) for r in rows],
            [
                ("payment", first["id"], "4830", "4830"),
                ("payment", second["id"], "1853", "6683"),
                ("refund", second["id"], "-1853", "4830"),
            ],
        )

    def test_header(self):
        text = ok(self.svc, "export_csv", kind="ledger")["csv"]
        self.assertEqual(text, "at,kind,order_id,amount_cents,balance_cents\n")

    def test_ledger_command_returns_integers(self):
        order = place_and_pay(self.svc, self.bob["id"], [("MUG-1", 2)])
        result = ok(self.svc, "ledger")
        self.assertEqual(result["balance_cents"], 3071)
        self.assertEqual(result["entries"][0]["amount_cents"], 3071)
        self.assertEqual(result["entries"][0]["order_id"], order["id"])


if __name__ == "__main__":
    unittest.main()
