"""Plain text invoices."""

from . import customers, orders
from .errors import StateError
from .money import format_cents
from .pricing import line_total

WIDTH = 48


def _row(left, right):
    return left + right.rjust(WIDTH - len(left))


def render_invoice(svc, order_id):
    order = orders.get_order(svc, order_id)
    if order["status"] in (orders.DRAFT, orders.CANCELLED):
        raise StateError(f"order {order['id']} has no invoice while it is {order['status']}")
    customer = customers.get_customer(svc, order["customer_id"])
    rows = [
        f"INVOICE for order {order['id']}",
        f"Customer: {customer['name']} <{customer['email']}>",
        "-" * WIDTH,
    ]
    for line in order["lines"]:
        label = f"{line['quantity']} x {line['name']}"
        rows.append(_row(label, format_cents(line_total(line))))
    rows.append("-" * WIDTH)
    rows.append(_row("Subtotal", format_cents(order["subtotal_cents"])))
    if order["discount_cents"]:
        rows.append(_row("Discount", "-" + format_cents(order["discount_cents"])))
    rows.append(_row("Tax", format_cents(order["tax_cents"])))
    rows.append(_row("Shipping", format_cents(order["shipping_cents"])))
    rows.append(_row("Total", format_cents(order["total_cents"])))
    if order["refunded_cents"]:
        rows.append(_row("Refunded", "-" + format_cents(order["refunded_cents"])))
    return "\n".join(rows) + "\n"
