import unittest

from shop.pricing import total_cents


class TestPricing(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total_cents([(250, 2), (100, 1)]), 600)
