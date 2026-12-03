import unittest

from shop.refund import refund_cents, within_window


class TestD1Rounding(unittest.TestCase):
    def test_half_up(self):
        self.assertEqual(refund_cents(1005, 50), 503)

    def test_half_up_again(self):
        self.assertEqual(refund_cents(1, 50), 1)


class TestD2Window(unittest.TestCase):
    def test_day_30(self):
        self.assertTrue(within_window(30))

    def test_day_31(self):
        self.assertFalse(within_window(31))


class TestD3Zero(unittest.TestCase):
    def test_zero_raises(self):
        with self.assertRaises(ValueError):
            refund_cents(1000, 0)
