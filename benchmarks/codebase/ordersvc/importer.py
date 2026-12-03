"""Bulk product import from CSV text.

Columns: sku, name, price, on_hand. ``price`` is a decimal amount such as
``12.50``. Rows are applied one by one; a bad row is reported and skipped, it
does not stop the import.
"""

import csv
import io
import logging

from . import inventory
from .errors import ServiceError
from .money import parse_cents

log = logging.getLogger("ordersvc.importer")

REQUIRED_COLUMNS = ("sku", "name", "price")


def _parse_row(row):
    price = parse_cents(row["price"])
    raw_stock = (row.get("on_hand") or "0").strip()
    if not raw_stock.isdigit():
        raise ValueError(f"on_hand is not a count: {raw_stock!r}")
    return row["sku"].strip(), row["name"].strip(), price, int(raw_stock)


def import_products(svc, text):
    """Create products from CSV text and return a report of what happened."""
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    report = {"created": [], "skipped": [], "missing_columns": missing}
    if missing:
        return report
    for number, row in enumerate(reader, start=2):
        try:
            sku, name, price, on_hand = _parse_row(row)
            inventory.create_product(svc, sku, name, price, on_hand)
        except (ValueError, ServiceError) as exc:
            reason = exc.message if isinstance(exc, ServiceError) else str(exc)
            report["skipped"].append({"line": number, "reason": reason})
            log.info("import_row_skipped line=%s", number)
        else:
            report["created"].append(sku)
    log.info("import_finished created=%s skipped=%s", len(report["created"]), len(report["skipped"]))
    return report


def export_products(svc):
    """The inverse of ``import_products``: current products as CSV text."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["sku", "name", "price", "on_hand"])
    for product in inventory.list_products(svc):
        cents = product["price_cents"]
        writer.writerow([product["sku"], product["name"], f"{cents // 100}.{cents % 100:02d}", product["on_hand"]])
    return out.getvalue()
