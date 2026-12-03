"""Products and stock levels.

``on_hand`` is what is physically in the warehouse. ``reserved`` is the part
of it promised to placed orders. What can still be sold is ``on_hand -
reserved``.
"""

import logging

from . import audit
from .errors import ConflictError, NotFoundError, StockError, ValidationError
from .money import is_cents

log = logging.getLogger("ordersvc.inventory")


def available(product):
    return product["on_hand"] - product["reserved"]


def _positive(quantity, what="quantity"):
    if not is_cents(quantity) or quantity <= 0:
        raise ValidationError(f"{what} must be a positive integer")
    return quantity


def create_product(svc, sku, name, price_cents, on_hand=0):
    if not isinstance(sku, str) or not sku:
        raise ValidationError("sku must not be empty")
    if not isinstance(name, str) or not name.strip():
        raise ValidationError("name must not be empty")
    if not is_cents(price_cents) or price_cents <= 0:
        raise ValidationError("price must be a positive number of cents")
    if not is_cents(on_hand) or on_hand < 0:
        raise ValidationError("on_hand must not be negative")
    if find_by_sku(svc, sku) is not None:
        raise ConflictError(f"sku {sku} already exists")
    product = {
        "id": svc.store.next_id("product"),
        "sku": sku,
        "name": name.strip(),
        "price_cents": price_cents,
        "on_hand": on_hand,
        "reserved": 0,
        "active": True,
        "created_at": svc.now(),
    }
    svc.store.put("products", product)
    audit.record(svc, "product.created", "product", product["id"], sku=sku)
    log.info("product_created product=%s sku=%s", product["id"], sku)
    return product


def find_by_sku(svc, sku):
    for product in svc.store.collection("products").values():
        if product["sku"] == sku:
            return product
    return None


def get_by_sku(svc, sku):
    product = find_by_sku(svc, sku)
    if product is None:
        raise NotFoundError(f"product {sku} not found")
    return product


def list_products(svc, active_only=False):
    products = sorted(svc.store.collection("products").values(), key=lambda p: p["id"])
    if active_only:
        products = [p for p in products if p["active"]]
    return products


def set_price(svc, sku, price_cents):
    product = get_by_sku(svc, sku)
    if not is_cents(price_cents) or price_cents <= 0:
        raise ValidationError("price must be a positive number of cents")
    previous = product["price_cents"]
    product["price_cents"] = price_cents
    audit.record(svc, "product.price_changed", "product", product["id"], previous=previous, price_cents=price_cents)
    log.info("product_price_changed product=%s from=%s to=%s", product["id"], previous, price_cents)
    return product


def deactivate(svc, sku):
    product = get_by_sku(svc, sku)
    product["active"] = False
    audit.record(svc, "product.deactivated", "product", product["id"])
    log.info("product_deactivated product=%s", product["id"])
    return product


def receive_stock(svc, sku, quantity, note=""):
    """Add units to the shelf: a delivery from a supplier, or a returned item."""
    product = get_by_sku(svc, sku)
    _positive(quantity)
    product["on_hand"] += quantity
    audit.record(svc, "inventory.received", "product", product["id"], quantity=quantity, note=note)
    log.info("stock_received product=%s quantity=%s", product["id"], quantity)
    return product


def write_off(svc, sku, quantity, reason):
    """Remove units that were lost or damaged. Reserved units cannot be written off."""
    product = get_by_sku(svc, sku)
    _positive(quantity)
    if quantity > available(product):
        raise StockError(f"product {sku} has only {available(product)} units free to write off")
    product["on_hand"] -= quantity
    audit.record(svc, "inventory.written_off", "product", product["id"], quantity=quantity, reason=reason)
    log.info("stock_written_off product=%s quantity=%s", product["id"], quantity)
    return product


def reserve(svc, sku, quantity):
    product = get_by_sku(svc, sku)
    _positive(quantity)
    if quantity > available(product):
        raise StockError(f"product {sku} has only {available(product)} units available")
    product["reserved"] += quantity
    audit.record(svc, "inventory.reserved", "product", product["id"], quantity=quantity)
    log.info("stock_reserved product=%s quantity=%s", product["id"], quantity)
    return product


def release(svc, sku, quantity):
    product = get_by_sku(svc, sku)
    _positive(quantity)
    if quantity > product["reserved"]:
        raise StockError(f"product {sku} has only {product['reserved']} units reserved")
    product["reserved"] -= quantity
    audit.record(svc, "inventory.released", "product", product["id"], quantity=quantity)
    log.info("stock_released product=%s quantity=%s", product["id"], quantity)
    return product


def ship(svc, sku, quantity):
    """Units leave the warehouse: they stop being reserved and stop being on hand."""
    product = get_by_sku(svc, sku)
    _positive(quantity)
    if quantity > product["reserved"]:
        raise StockError(f"product {sku} has only {product['reserved']} units reserved")
    product["reserved"] -= quantity
    product["on_hand"] -= quantity
    audit.record(svc, "inventory.shipped", "product", product["id"], quantity=quantity)
    log.info("stock_shipped product=%s quantity=%s", product["id"], quantity)
    return product


def low_stock(svc, threshold):
    """Active products whose available units are at or below the threshold."""
    found = [p for p in list_products(svc, active_only=True) if available(p) <= threshold]
    return sorted(found, key=lambda p: (available(p), p["sku"]))
