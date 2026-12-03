"""Free text lookups for the support team."""

from . import customers, inventory, orders


def _matches(needle, *fields):
    needle = needle.strip().lower()
    return any(needle in str(field).lower() for field in fields)


def find_customers(svc, text):
    if not text.strip():
        return []
    return [c for c in customers.list_customers(svc) if _matches(text, c["name"], c["email"])]


def find_products(svc, text):
    if not text.strip():
        return []
    return [p for p in inventory.list_products(svc) if _matches(text, p["sku"], p["name"])]


def find_orders_for(svc, text):
    """Orders of every customer whose name or email contains the text."""
    ids = {c["id"] for c in find_customers(svc, text)}
    return [o for o in orders.list_orders(svc) if o["customer_id"] in ids]
