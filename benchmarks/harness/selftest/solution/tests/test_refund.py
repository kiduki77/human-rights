import unittest

from shop.refund import refund_cents


class TestRefund(unittest.TestCase):
    def test_half(self):
        self.assertEqual(refund_cents(1000, 50), 500)

    def test_rounds_half_up(self):
        self.assertEqual(refund_cents(1005, 50), 503)
