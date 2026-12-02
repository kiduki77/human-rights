"""Housekeeping jobs run by hand or from cron."""

import logging

from . import audit, inventory, orders
from .clock import DAY

log = logging.getLogger("ordersvc.maintenance")

HOLDING = (orders.PLACED, orders.PAID)


def purge_stale_drafts(svc, older_than_days=30):
    """Delete draft orders nobody touched for a while. Returns the removed ids."""
    cutoff = svc.now() - older_than_days * DAY
    removed = []
    for order in orders.list_orders(svc, status=orders.DRAFT):
        if order["created_at"] < cutoff:
            del svc.store.collection("orders")[str(order["id"])]
            removed.append(order["id"])
            audit.record(svc, "order.purged", "order", order["id"])
    log.info("drafts_purged count=%s", len(removed))
    return removed


def expected_reservations(svc):
    """Units that should be reserved: every line of an order that is placed or paid."""
    expected = {}
    for order in orders.list_orders(svc):
        if order["status"] not in HOLDING:
            continue
        for line in order["lines"]:
            expected[line["sku"]] = expected.get(line["sku"], 0) + line["quantity"]
    return expected


def check_integrity(svc):
    """Look for data that disagrees with itself. Returns a list of problem strings."""
    problems = []
    expected = expected_reservations(svc)
    for product in inventory.list_products(svc):
        want = expected.get(product["sku"], 0)
        if product["reserved"] != want:
            problems.append(f"product {product['sku']} reserves {product['reserved']} but orders hold {want}")
        if product["on_hand"] < product["reserved"]:
            problems.append(f"product {product['sku']} has more reserved than on hand")
    for order in orders.list_orders(svc):
        if order["status"] == orders.DRAFT:
            continue
        parts = order["subtotal_cents"] - order["discount_cents"] + order["tax_cents"] + order["shipping_cents"]
        if parts != order["total_cents"]:
            problems.append(f"order {order['id']} total does not add up")
        if order["refunded_cents"] > order["total_cents"]:
            problems.append(f"order {order['id']} refunded more than it cost")
    log.info("integrity_checked problems=%s", len(problems))
    return problems
