"""Intent t8-refunds-csv: the refunds export shows each refund's amount the standard way.

Entry points relied on: the ``export_csv`` command with ``kind="refunds"`` (``{"csv": ...}``) and
the ``refund_order`` command. The ``amount`` column is read by its header name; the standard way is
``money.format_cents`` ($18.53, not $18.5).
"""

import unittest

from hidden_tests.support import export_rows, make_service, place_and_pay, refund, seed_shop


class RefundsCsvTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_amounts(self):
        first = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        second = place_and_pay(self.svc, self.ada["id"], [("MUG-1", 1)])
        refund(self.svc, first["id"])
        refund(self.svc, second["id"])
        rows = export_rows(self.svc, "refunds")
        self.assertEqual([(int(r["order_id"]), r["amount"]) for r in rows], [(first["id"], "$48.30"), (second["id"], "$18.53")])


if __name__ == "__main__":
    unittest.main()
