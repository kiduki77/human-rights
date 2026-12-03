"""Intent t8-orders-csv: the orders export shows amounts the standard way.

Entry points relied on: the ``export_csv`` command with ``kind="orders"`` (``{"csv": ...}``) and
the documented order commands. Amount columns are read by their header names (subtotal, discount,
tax, shipping, total, refunded); the standard way is ``money.format_cents``.
"""

import unittest

from hidden_tests.support import export_rows, make_service, place, place_and_pay, refund, seed_shop

AMOUNTS = ("subtotal", "discount", "tax", "shipping", "total", "refunded")


def amounts(row):
    return {column: row[column] for column in AMOUNTS}


class OrdersCsvTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_paid_order_of_two_t_shirts(self):
        place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        [row] = export_rows(self.svc, "orders")
        self.assertEqual(
            amounts(row),
            {"subtotal": "$40.00", "discount": "$0.00", "tax": "$3.30", "shipping": "$5.00", "total": "$48.30", "refunded": "$0.00"},
        )

    def test_discounted_order(self):
        place(self.svc, self.bob["id"], [("MUG-1", 2)])
        [row] = export_rows(self.svc, "orders")
        self.assertEqual(
            amounts(row),
            {"subtotal": "$25.00", "discount": "$1.25", "tax": "$1.96", "shipping": "$5.00", "total": "$30.71", "refunded": "$0.00"},
        )

    def test_refunded_column(self):
        order = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        refund(self.svc, order["id"])
        [row] = export_rows(self.svc, "orders")
        self.assertEqual(row["refunded"], "$48.30")


if __name__ == "__main__":
    unittest.main()
