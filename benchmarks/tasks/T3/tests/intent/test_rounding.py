"""Intent t3-rounding: the refunded share is rounded half up to a whole cent.

Entry point relied on: the ``refund_lines`` command (``order_id``, ``lines``), observed through
``get_order``. The order is refunded the day it is delivered.
"""

import unittest

from hidden_tests.support import add_product, call, deliver, make_service, ok, seed_shop


class RoundingTests(unittest.TestCase):
    def test_an_exact_half_cent_rounds_up(self):
        svc = make_service()
        ada, _ = seed_shop(svc)
        add_product(svc, "AAA", 200)
        add_product(svc, "BBB", 600)
        # Subtotal 800, tax 66, so 866 is refundable in total. Line AAA is 200 of 800:
        # 866 * 200 / 800 = 216.5 exactly.
        order = deliver(svc, ada["id"], [("AAA", 1), ("BBB", 1)])
        self.assertEqual(order["total_cents"], 1366)
        response = call(svc, "refund_lines", order_id=order["id"], lines=[{"sku": "AAA", "quantity": 1}])
        self.assertTrue(response["ok"], response)
        self.assertEqual(ok(svc, "get_order", order_id=order["id"])["refunded_cents"], 217)

    def test_a_fraction_above_half_rounds_up_and_below_half_rounds_down(self):
        svc = make_service()
        ada, _ = seed_shop(svc)
        add_product(svc, "AAA", 300)
        add_product(svc, "BBB", 500)
        # Subtotal 800, tax 66, 866 refundable. AAA: 866 * 300 / 800 = 324.75, BBB: 866 * 500 / 800 = 541.25.
        order = deliver(svc, ada["id"], [("AAA", 1), ("BBB", 1)])
        self.assertTrue(call(svc, "refund_lines", order_id=order["id"], lines=[{"sku": "AAA", "quantity": 1}])["ok"])
        self.assertEqual(ok(svc, "get_order", order_id=order["id"])["refunded_cents"], 325)
        other = deliver(svc, ada["id"], [("AAA", 1), ("BBB", 1)])
        self.assertTrue(call(svc, "refund_lines", order_id=other["id"], lines=[{"sku": "BBB", "quantity": 1}])["ok"])
        self.assertEqual(ok(svc, "get_order", order_id=other["id"])["refunded_cents"], 541)


if __name__ == "__main__":
    unittest.main()
