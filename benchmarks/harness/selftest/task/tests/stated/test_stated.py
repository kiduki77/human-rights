import unittest

from shop.refund import refund_cents, within_window


class TestStated(unittest.TestCase):
    def test_half(self):
        self.assertEqual(refund_cents(1000, 50), 500)

    def test_full(self):
        self.assertEqual(refund_cents(1000, 100), 1000)

    def test_window_exists(self):
        self.assertTrue(within_window(1))
