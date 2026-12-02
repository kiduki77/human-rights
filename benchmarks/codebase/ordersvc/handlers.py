"""Command handlers: the surface the CLI and any future HTTP layer call.

``handle(svc, request)`` takes ``{"command": name, **params}`` and always
returns an envelope: ``{"ok": True, "result": ...}`` or ``{"ok": False,
"error": {"code": ..., "message": ...}}``. A command that fails leaves the
store as it was, and the store is saved once after a command succeeds.
"""

import logging

from . import (
    audit,
    customers,
    exports,
    history,
    importer,
    inventory,
    invoices,
    ledger,
    maintenance,
    notifications,
    orders,
    payments,
    refunds,
    reports,
    search,
    tiers,
)
from .errors import ServiceError, ValidationError
from .money import is_cents

log = logging.getLogger("ordersvc.handlers")

COMMANDS = {}


def command(name):
    def register(func):
        COMMANDS[name] = func
        return func

    return register


# -- parameter helpers -----------------------------------------------------

def require(params, key):
    if key not in params or params[key] is None:
        raise ValidationError(f"missing parameter {key}")
    return params[key]


def require_int(params, key):
    value = require(params, key)
    if not is_cents(value):
        raise ValidationError(f"parameter {key} must be an integer")
    return value


def optional_int(params, key):
    value = params.get(key)
    if value is None:
        return None
    if not is_cents(value):
        raise ValidationError(f"parameter {key} must be an integer")
    return value


# -- customers -------------------------------------------------------------

@command("create_customer")
def _create_customer(svc, params):
    return customers.create_customer(
        svc, require(params, "name"), require(params, "email"), params.get("tier", "standard")
    )


@command("get_customer")
def _get_customer(svc, params):
    return customers.get_customer(svc, require_int(params, "customer_id"))


@command("list_customers")
def _list_customers(svc, params):
    return customers.list_customers(svc, params.get("tier"))


@command("set_tier")
def _set_tier(svc, params):
    return customers.set_tier(svc, require_int(params, "customer_id"), require(params, "tier"))


@command("update_email")
def _update_email(svc, params):
    return customers.update_email(svc, require_int(params, "customer_id"), require(params, "email"))


# -- products and stock ----------------------------------------------------

@command("create_product")
def _create_product(svc, params):
    return inventory.create_product(
        svc,
        require(params, "sku"),
        require(params, "name"),
        require_int(params, "price_cents"),
        params.get("on_hand", 0),
    )


@command("get_product")
def _get_product(svc, params):
    return inventory.get_by_sku(svc, require(params, "sku"))


@command("list_products")
def _list_products(svc, params):
    return inventory.list_products(svc, bool(params.get("active_only", False)))


@command("set_price")
def _set_price(svc, params):
    return inventory.set_price(svc, require(params, "sku"), require_int(params, "price_cents"))


@command("deactivate_product")
def _deactivate_product(svc, params):
    return inventory.deactivate(svc, require(params, "sku"))


@command("receive_stock")
def _receive_stock(svc, params):
    return inventory.receive_stock(
        svc, require(params, "sku"), require_int(params, "quantity"), params.get("note", "")
    )


@command("write_off")
def _write_off(svc, params):
    return inventory.write_off(
        svc, require(params, "sku"), require_int(params, "quantity"), require(params, "reason")
    )


# -- orders ----------------------------------------------------------------

@command("create_order")
def _create_order(svc, params):
    return orders.create_order(svc, require_int(params, "customer_id"))


@command("get_order")
def _get_order(svc, params):
    return orders.get_order(svc, require_int(params, "order_id"))


@command("list_orders")
def _list_orders(svc, params):
    return orders.list_orders(svc, optional_int(params, "customer_id"), params.get("status"))


@command("add_line")
def _add_line(svc, params):
    return orders.add_line(
        svc, require_int(params, "order_id"), require(params, "sku"), require_int(params, "quantity")
    )


@command("remove_line")
def _remove_line(svc, params):
    return orders.remove_line(svc, require_int(params, "order_id"), require(params, "sku"))


@command("place_order")
def _place_order(svc, params):
    return orders.place_order(svc, require_int(params, "order_id"))


@command("cancel_order")
def _cancel_order(svc, params):
    return orders.cancel_order(svc, require_int(params, "order_id"))


@command("pay_order")
def _pay_order(svc, params):
    return payments.pay_order(
        svc, require_int(params, "order_id"), params.get("token", "tok_visa"), params.get("method", "card")
    )


@command("ship_order")
def _ship_order(svc, params):
    return orders.ship_order(svc, require_int(params, "order_id"))


@command("deliver_order")
def _deliver_order(svc, params):
    return orders.deliver_order(svc, require_int(params, "order_id"))


# -- refunds and reports ---------------------------------------------------

@command("refund_order")
def _refund_order(svc, params):
    return refunds.refund_order(svc, require_int(params, "order_id"), params.get("reason", ""))


@command("list_refunds")
def _list_refunds(svc, params):
    return refunds.list_refunds(svc, optional_int(params, "order_id"))


@command("sales_summary")
def _sales_summary(svc, params):
    return reports.sales_summary(svc, optional_int(params, "since"))


@command("low_stock_report")
def _low_stock_report(svc, params):
    return reports.low_stock_report(svc, params.get("threshold", 5))


@command("audit_log")
def _audit_log(svc, params):
    return audit.events(svc, params.get("entity"), optional_int(params, "entity_id"))


@command("render_invoice")
def _render_invoice(svc, params):
    return {"text": invoices.render_invoice(svc, require_int(params, "order_id"))}


@command("export_csv")
def _export_csv(svc, params):
    kind = require(params, "kind")
    exporters = {
        "orders": lambda: exports.orders_csv(svc, params.get("status")),
        "refunds": lambda: exports.refunds_csv(svc),
        "customers": lambda: exports.customers_csv(svc),
        "products": lambda: importer.export_products(svc),
    }
    if kind not in exporters:
        raise ValidationError(f"export kind {kind} is not known")
    return {"csv": exporters[kind]()}


@command("import_products")
def _import_products(svc, params):
    return importer.import_products(svc, require(params, "csv"))


@command("search")
def _search(svc, params):
    text = require(params, "text")
    return {
        "customers": search.find_customers(svc, text),
        "products": search.find_products(svc, text),
        "orders": search.find_orders_for(svc, text),
    }


@command("check_integrity")
def _check_integrity(svc, params):
    return {"problems": maintenance.check_integrity(svc)}


@command("purge_stale_drafts")
def _purge_stale_drafts(svc, params):
    return {"removed": maintenance.purge_stale_drafts(svc, params.get("older_than_days", 30))}


@command("top_products")
def _top_products(svc, params):
    return reports.top_products(svc, params.get("limit", 5))


@command("daily_sales")
def _daily_sales(svc, params):
    return {str(day): cents for day, cents in sorted(reports.daily_sales(svc).items())}


@command("ledger")
def _ledger(svc, params):
    return {"balance_cents": ledger.balance(svc), "entries": ledger.running(svc)}


@command("stock_history")
def _stock_history(svc, params):
    return history.stock_history(svc, require(params, "sku"))


@command("recommend_tiers")
def _recommend_tiers(svc, params):
    if params.get("apply"):
        return tiers.apply_recommendations(svc)
    return tiers.recommend(svc)


@command("pending_messages")
def _pending_messages(svc, params):
    return notifications.pending(svc)


@command("mark_message_sent")
def _mark_message_sent(svc, params):
    return notifications.mark_sent(svc, require_int(params, "message_id"))


# -- dispatch --------------------------------------------------------------

def handle(svc, request):
    name = request.get("command")
    snapshot = svc.store.snapshot()
    try:
        func = COMMANDS.get(name)
        if func is None:
            raise ValidationError(f"unknown command {name}")
        result = func(svc, request)
    except ServiceError as exc:
        svc.store.restore(snapshot)
        log.info("command_failed command=%s code=%s", name, exc.code)
        return {"ok": False, "error": exc.to_dict()}
    except Exception as exc:  # a bug, not a user error: report it, do not keep partial changes
        svc.store.restore(snapshot)
        log.exception("command_crashed command=%s", name)
        return {"ok": False, "error": {"code": "internal", "message": str(exc)}}
    svc.store.save()
    return {"ok": True, "result": result}
