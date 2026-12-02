"""Read-only reports."""

from . import inventory, orders
from .clock import DAY

COUNTED = (orders.PAID, orders.SHIPPED, orders.DELIVERED)


def sales_summary(svc, since=None):
    """Totals over orders that are paid and not refunded, optionally from a time on."""
    summary = {
        "orders": 0,
        "gross_cents": 0,
        "discount_cents": 0,
        "tax_cents": 0,
        "shipping_cents": 0,
        "net_cents": 0,
        "refunded_cents": 0,
    }
    for order in orders.list_orders(svc):
        summary["refunded_cents"] += order["refunded_cents"]
        if order["status"] not in COUNTED:
            continue
        if since is not None and order["paid_at"] < since:
            continue
        summary["orders"] += 1
        summary["gross_cents"] += order["subtotal_cents"]
        summary["discount_cents"] += order["discount_cents"]
        summary["tax_cents"] += order["tax_cents"]
        summary["shipping_cents"] += order["shipping_cents"]
        summary["net_cents"] += order["total_cents"]
    return summary


def low_stock_report(svc, threshold=5):
    return [
        {"sku": p["sku"], "name": p["name"], "available": inventory.available(p)}
        for p in inventory.low_stock(svc, threshold)
    ]


def top_products(svc, limit=5):
    """Best sellers by units, over the same orders the sales summary counts."""
    units = {}
    for order in orders.list_orders(svc):
        if order["status"] not in COUNTED:
            continue
        for line in order["lines"]:
            units[line["sku"]] = units.get(line["sku"], 0) + line["quantity"]
    ranked = sorted(units.items(), key=lambda item: (-item[1], item[0]))
    return [{"sku": sku, "units": count} for sku, count in ranked[:limit]]


def daily_sales(svc):
    """Net sales per day (whole days since the epoch), by the day the order was paid."""
    days = {}
    for order in orders.list_orders(svc):
        if order["status"] not in COUNTED:
            continue
        day = order["paid_at"] // DAY
        days[day] = days.get(day, 0) + order["total_cents"]
    return days


def customer_totals(svc):
    """Orders and spend per customer, counting the same orders as the sales summary."""
    totals = {}
    for order in orders.list_orders(svc):
        if order["status"] not in COUNTED:
            continue
        entry = totals.setdefault(order["customer_id"], {"orders": 0, "spent_cents": 0})
        entry["orders"] += 1
        entry["spent_cents"] += order["total_cents"]
    return totals
