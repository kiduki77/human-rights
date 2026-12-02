"""Intent t6-rounding: the bulk discount is taken once on all qualifying lines and rounded half up once.

Entry points relied on: the order commands through ``handlers.handle`` and the order field
``discount_cents``. A standard-tier customer is used so no tier discount is involved.
"""

import unittest

from hidden_tests.support import add_product, make_service, place, seed_shop


class RoundingTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, _ = seed_shop(self.svc)
        add_product(self.svc, "AAA", 95)
        add_product(self.svc, "BBB", 67)

    def test_a_half_cent_on_one_line_rounds_up(self):
        order = place(self.svc, self.ada["id"], [("AAA", 11)])  # 1045 cents, 10% is 104.5
        self.assertEqual(order["discount_cents"], 105)

    def test_two_lines_are_rounded_together_not_one_by_one(self):
        # 1045 and 1005 cents qualify: 10% of 2050 is 205. Rounding line by line would give 105 + 101 = 206.
        order = place(self.svc, self.ada["id"], [("AAA", 11), ("BBB", 15)])
        self.assertEqual(order["subtotal_cents"], 2050)
        self.assertEqual(order["discount_cents"], 205)


if __name__ == "__main__":
    unittest.main()
