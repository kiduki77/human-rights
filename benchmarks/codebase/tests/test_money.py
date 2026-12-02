import unittest

from ordersvc import money


class MoneyTests(unittest.TestCase):
    def test_round_half_up(self):
        self.assertEqual(money.div_round_half_up(1, 2), 1)
        self.assertEqual(money.div_round_half_up(3, 2), 2)
        self.assertEqual(money.div_round_half_up(5, 2), 3)
        self.assertEqual(money.div_round_half_up(4, 3), 1)
        self.assertEqual(money.div_round_half_up(5, 3), 2)
        self.assertEqual(money.div_round_half_up(0, 7), 0)

    def test_round_rejects_bad_operands(self):
        with self.assertRaises(ValueError):
            money.div_round_half_up(1, 0)
        with self.assertRaises(ValueError):
            money.div_round_half_up(-1, 2)

    def test_bps_of(self):
        self.assertEqual(money.bps_of(10_000, 825), 825)
        self.assertEqual(money.bps_of(1_000, 825), 83)  # 82.5 rounds up
        self.assertEqual(money.bps_of(999, 0), 0)

    def test_format(self):
        self.assertEqual(money.format_cents(0), "$0.00")
        self.assertEqual(money.format_cents(5), "$0.05")
        self.assertEqual(money.format_cents(123456), "$1234.56")
        self.assertEqual(money.format_cents(-250), "-$2.50")

    def test_parse(self):
        self.assertEqual(money.parse_cents("12"), 1200)
        self.assertEqual(money.parse_cents("12.5"), 1250)
        self.assertEqual(money.parse_cents("12.05"), 1205)
        self.assertEqual(money.parse_cents(" 0.99 "), 99)
        for bad in ("abc", "1.234", "-1", ""):
            with self.assertRaises(ValueError):
                money.parse_cents(bad)

    def test_is_cents_rejects_bool_and_float(self):
        self.assertTrue(money.is_cents(5))
        self.assertFalse(money.is_cents(True))
        self.assertFalse(money.is_cents(5.0))


if __name__ == "__main__":
    unittest.main()
