"""CSV exports for the accounting team."""

import csv
import io

from . import customers, orders, refunds
from .money import format_cents

ORDER_COLUMNS = (
    "order_id",
    "customer_id",
    "status",
    "placed_at",
    "subtotal",
    "discount",
    "tax",
    "shipping",
    "total",
    "refunded",
)


def _writer(out):
    return csv.writer(out, lineterminator="\n")


def orders_csv(svc, status=None):
    out = io.StringIO()
    writer = _writer(out)
    writer.writerow(ORDER_COLUMNS)
    for order in orders.list_orders(svc, status=status):
        if order["status"] == orders.DRAFT:
            continue
        writer.writerow(
            [
                order["id"],
                order["customer_id"],
                order["status"],
                order["placed_at"],
                format_cents(order["subtotal_cents"]),
                format_cents(order["discount_cents"]),
                format_cents(order["tax_cents"]),
                format_cents(order["shipping_cents"]),
                format_cents(order["total_cents"]),
                format_cents(order["refunded_cents"]),
            ]
        )
    return out.getvalue()


def refunds_csv(svc):
    out = io.StringIO()
    writer = _writer(out)
    writer.writerow(["refund_id", "order_id", "amount", "reason", "created_at"])
    for refund in refunds.list_refunds(svc):
        writer.writerow(
            [refund["id"], refund["order_id"], format_cents(refund["amount_cents"]), refund["reason"], refund["created_at"]]
        )
    return out.getvalue()


def customers_csv(svc):
    out = io.StringIO()
    writer = _writer(out)
    writer.writerow(["customer_id", "name", "email", "tier", "created_at"])
    for customer in customers.list_customers(svc):
        writer.writerow(
            [customer["id"], customer["name"], customer["email"], customer["tier"], customer["created_at"]]
        )
    return out.getvalue()
