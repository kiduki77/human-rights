"""Intent t11-rewards: the store credit in loyalty_rewards rounds half up to the cent.

Entry points relied on: the ``loyalty_rewards`` command through ``handlers.handle`` (a list of
``{"customer_id", "tier", "spent_cents", "reward_cents"}``), ``tiers.rewards(svc)``, and the documented
customer and order commands. Gold earns 2% of spend back and silver 1%.
"""

import unittest

from ordersvc import tiers

from hidden_tests.support import make_service, ok, place_and_pay, seed_shop


def reward_for(rows, customer_id):
    for row in rows:
        if row["customer_id"] == customer_id:
            return row
    raise AssertionError(f"no reward row for customer {customer_id}: {rows}")


class LoyaltyRewardRoundingTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.ada, self.bob = seed_shop(self.svc)

    def test_gold_reward_on_33_75_is_68_cents(self):
        order = place_and_pay(self.svc, self.bob["id"], [("TEE-1", 1), ("PEN-1", 4)])
        self.assertEqual(order["total_cents"], 3375)
        row = reward_for(ok(self.svc, "loyalty_rewards"), self.bob["id"])
        self.assertEqual(row["spent_cents"], 3375)
        self.assertEqual(row["reward_cents"], 68)  # 2% of 3375 is 67.5

    def test_silver_reward_through_the_service_function(self):
        cy = ok(self.svc, "create_customer", name="Cy", email="cy@example.com", tier="silver")
        order = place_and_pay(self.svc, cy["id"], [("MUG-1", 2), ("TEE-1", 3), ("PEN-1", 3)])
        self.assertEqual(order["total_cents"], 10150)
        self.assertEqual(reward_for(tiers.rewards(self.svc), cy["id"])["reward_cents"], 102)  # 101.5


if __name__ == "__main__":
    unittest.main()
