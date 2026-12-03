r"""Order lifecycle.

    draft -> placed -> paid -> shipped -> delivered
       \        \
        +--------+--> cancelled          (any paid order may end as refunded)

Stock is reserved when an order is placed, leaves the warehouse when it is
shipped, and is released again if the order is cancelled.
"""

import logging

from . import audit, customers, inventory, notifications, pricing
from .errors import NotFoundError, StateError, StockError, ValidationError
from .money import is_cents

log = logging.getLogger("ordersvc.orders")

DRAFT = "draft"
PLACED = "placed"
PAID = "paid"
SHIPPED = "shipped"
DELIVERED = "delivered"
CANCELLED = "cancelled"
REFUNDED = "refunded"

STATUSES = (DRAFT, PLACED, PAID, SHIPPED, DELIVERED, CANCELLED, REFUNDED)


def get_order(svc, order_id):
    order = svc.store.get("orders", order_id)
    if order is None:
        raise NotFoundError(f"order {order_id} not found")
    return order


def create_order(svc, customer_id):
    customer = customers.get_customer(svc, customer_id)
    order = {
        "id": svc.store.next_id("order"),
        "customer_id": customer["id"],
        "status": DRAFT,
        "lines": [],
        "subtotal_cents": 0,
        "discount_cents": 0,
        "tax_cents": 0,
        "shipping_cents": 0,
        "total_cents": 0,
        "refunded_cents": 0,
        "created_at": svc.now(),
        "placed_at": None,
        "paid_at": None,
        "shipped_at": None,
        "delivered_at": None,
        "cancelled_at": None,
    }
    svc.store.put("orders", order)
    audit.record(svc, "order.created", "order", order["id"], customer_id=customer["id"])
    log.info("order_created order=%s customer=%s", order["id"], customer["id"])
    return order


def _reprice(svc, order):
    customer = customers.get_customer(svc, order["customer_id"])
    order.update(pricing.price_order(order["lines"], customer["tier"]))


def _editable(svc, order_id):
    order = get_order(svc, order_id)
    if order["status"] != DRAFT:
        raise StateError(f"order {order['id']} is not a draft")
    return order


def add_line(svc, order_id, sku, quantity):
    order = _editable(svc, order_id)
    if not is_cents(quantity) or quantity <= 0:
        raise ValidationError("quantity must be a positive integer")
    product = inventory.get_by_sku(svc, sku)
    if not product["active"]:
        raise StateError(f"product {sku} is no longer sold")
    for line in order["lines"]:
        if line["sku"] == product["sku"]:
            line["quantity"] += quantity
            break
    else:
        order["lines"].append(
            {
                "sku": product["sku"],
                "name": product["name"],
                "quantity": quantity,
                "unit_price_cents": product["price_cents"],
            }
        )
    _reprice(svc, order)
    audit.record(svc, "order.line_added", "order", order["id"], sku=product["sku"], quantity=quantity)
    log.info("order_line_added order=%s sku=%s quantity=%s", order["id"], product["sku"], quantity)
    return order


def remove_line(svc, order_id, sku):
    order = _editable(svc, order_id)
    remaining = [line for line in order["lines"] if line["sku"] != sku]
    if len(remaining) == len(order["lines"]):
        raise NotFoundError(f"order {order['id']} has no line for {sku}")
    order["lines"] = remaining
    _reprice(svc, order)
    audit.record(svc, "order.line_removed", "order", order["id"], sku=sku)
    log.info("order_line_removed order=%s sku=%s", order["id"], sku)
    return order


def place_order(svc, order_id):
    order = _editable(svc, order_id)
    if not order["lines"]:
        raise ValidationError(f"order {order['id']} has no lines")
    # Check every line first so a shortage leaves no reservation behind.
    for line in order["lines"]:
        product = inventory.get_by_sku(svc, line["sku"])
        if line["quantity"] > inventory.available(product):
            raise StockError(
                f"product {line['sku']} has only {inventory.available(product)} units available"
            )
    for line in order["lines"]:
        inventory.reserve(svc, line["sku"], line["quantity"])
    _reprice(svc, order)
    order["status"] = PLACED
    order["placed_at"] = svc.now()
    audit.record(svc, "order.placed", "order", order["id"], total_cents=order["total_cents"])
    notifications.order_event(svc, order, "order_placed")
    log.info("order_placed order=%s customer=%s total=%s", order["id"], order["customer_id"], order["total_cents"])
    return order


def cancel_order(svc, order_id):
    order = get_order(svc, order_id)
    if order["status"] not in (DRAFT, PLACED):
        raise StateError(f"order {order['id']} cannot be cancelled once it is {order['status']}")
    if order["status"] == PLACED:
        release_reservations(svc, order)
    order["status"] = CANCELLED
    order["cancelled_at"] = svc.now()
    audit.record(svc, "order.cancelled", "order", order["id"])
    if order["placed_at"] is not None:
        notifications.order_event(svc, order, "order_cancelled")
    log.info("order_cancelled order=%s", order["id"])
    return order


def release_reservations(svc, order):
    for line in order["lines"]:
        inventory.release(svc, line["sku"], line["quantity"])


def ship_order(svc, order_id):
    order = get_order(svc, order_id)
    if order["status"] != PAID:
        raise StateError(f"order {order['id']} cannot be shipped until it is paid")
    for line in order["lines"]:
        inventory.ship(svc, line["sku"], line["quantity"])
    order["status"] = SHIPPED
    order["shipped_at"] = svc.now()
    audit.record(svc, "order.shipped", "order", order["id"])
    notifications.order_event(svc, order, "order_shipped")
    log.info("order_shipped order=%s", order["id"])
    return order


def deliver_order(svc, order_id):
    order = get_order(svc, order_id)
    if order["status"] != SHIPPED:
        raise StateError(f"order {order['id']} cannot be delivered before it is shiped")
    order["status"] = DELIVERED
    order["delivered_at"] = svc.now()
    audit.record(svc, "order.delivered", "order", order["id"])
    notifications.order_event(svc, order, "order_delivered")
    log.info("order_delivered order=%s", order["id"])
    return order


def list_orders(svc, customer_id=None, status=None):
    found = []
    for order in svc.store.collection("orders").values():
        if customer_id is not None and order["customer_id"] != customer_id:
            continue
        if status is not None and order["status"] != status:
            continue
        found.append(order)
    return sorted(found, key=lambda o: o["id"])
