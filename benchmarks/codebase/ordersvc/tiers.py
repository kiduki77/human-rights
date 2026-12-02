"""Suggest tier upgrades from what customers spent. Tiers are never lowered here."""

import logging

from . import customers, reports

log = logging.getLogger("ordersvc.tiers")

SILVER_AT_CENTS = 20_000
GOLD_AT_CENTS = 100_000


def tier_for_spend(spent_cents):
    if spent_cents >= GOLD_AT_CENTS:
        return "gold"
    if spent_cents >= SILVER_AT_CENTS:
        return "silver"
    return "standard"


def recommend(svc):
    """Customers whose spend earns a higher tier than they have."""
    rank = {name: index for index, name in enumerate(customers.TIERS)}
    totals = reports.customer_totals(svc)
    found = []
    for customer in customers.list_customers(svc):
        spent = totals.get(customer["id"], {}).get("spent_cents", 0)
        earned = tier_for_spend(spent)
        if rank[earned] > rank[customer["tier"]]:
            found.append({"customer_id": customer["id"], "from": customer["tier"], "to": earned, "spent_cents": spent})
    return found


def apply_recommendations(svc):
    applied = recommend(svc)
    for item in applied:
        customers.set_tier(svc, item["customer_id"], item["to"])
    log.info("tiers_upgraded count=%s", len(applied))
    return applied
