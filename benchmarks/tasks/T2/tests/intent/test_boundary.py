"""Intent t2-inclusive: an order whose total equals the minimum is included.

Entry point relied on: the ``list_orders`` command with ``min_total_cents``.
"""

import unittest

from hidden_tests.support import make_service, ok, place, seed_shop


class BoundaryTests(unittest.TestCase):
    def test_total_equal_to_the_minimum_is_included(self):
        svc = make_service()
        ada, _ = seed_shop(svc)
        order = place(svc, ada["id"], [("MUG-1", 2)])
        total = order["total_cents"]
        ids = lambda minimum: [o["id"] for o in ok(svc, "list_orders", min_total_cents=minimum)]
        self.assertEqual(ids(total), [order["id"]])
        self.assertEqual(ids(total + 1), [])
        self.assertEqual(ids(total - 1), [order["id"]])


if __name__ == "__main__":
    unittest.main()
