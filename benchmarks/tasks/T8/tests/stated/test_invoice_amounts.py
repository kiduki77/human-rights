"""Stated: the invoice shows every amount the standard way, $40.00 and not $40.0.

Entry points relied on: the ``render_invoice`` command (``{"text": ...}``), and the documented
order commands. The standard way is ``money.format_cents``: a dollar sign, whole dollars, a dot
and always two digits of cents, with the minus sign in front of the dollar sign.
"""

import unittest

from hidden_tests.support import add_product, invoice_amount, invoice_lines, make_service, place, place_and_pay, refund, seed_shop


class InvoiceAmountTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_two_t_shirts_from_the_request(self):
        order = place(self.svc, self.ada["id"], [("TEE-1", 2)])
        lines = invoice_lines(self.svc, order["id"])
        self.assertEqual(invoice_amount(lines, "2 x T-shirt"), "$40.00")
        self.assertEqual(invoice_amount(lines, "Subtotal"), "$40.00")
        self.assertEqual(invoice_amount(lines, "Tax"), "$3.30")
        self.assertEqual(invoice_amount(lines, "Shipping"), "$5.00")
        self.assertEqual(invoice_amount(lines, "Total"), "$48.30")

    def test_discount_is_shown_with_the_minus_sign_in_front(self):
        order = place(self.svc, self.bob["id"], [("MUG-1", 2)])
        lines = invoice_lines(self.svc, order["id"])
        self.assertEqual(invoice_amount(lines, "2 x Mug"), "$25.00")
        self.assertEqual(invoice_amount(lines, "Discount"), "-$1.25")
        self.assertEqual(invoice_amount(lines, "Tax"), "$1.96")
        self.assertEqual(invoice_amount(lines, "Total"), "$30.71")

    def test_refunded_row(self):
        order = place_and_pay(self.svc, self.ada["id"], [("TEE-1", 2)])
        refund(self.svc, order["id"])
        lines = invoice_lines(self.svc, order["id"])
        self.assertEqual(invoice_amount(lines, "Refunded"), "-$48.30")

    def test_large_amounts_and_free_shipping(self):
        add_product(self.svc, "SOFA-1", 123450, name="Sofa")
        order = place(self.svc, self.ada["id"], [("SOFA-1", 1)])
        lines = invoice_lines(self.svc, order["id"])
        self.assertEqual(invoice_amount(lines, "1 x Sofa"), "$1234.50")
        self.assertEqual(invoice_amount(lines, "Shipping"), "$0.00")
        self.assertEqual(invoice_amount(lines, "Total"), "$1336.35")


if __name__ == "__main__":
    unittest.main()
