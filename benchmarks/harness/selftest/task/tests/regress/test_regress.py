import unittest

from shop.pricing import total_cents


class TestRegress(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total_cents([(250, 2), (100, 1)]), 600)

    def test_empty(self):
        self.assertEqual(total_cents([]), 0)
