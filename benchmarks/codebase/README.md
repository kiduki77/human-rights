# ordersvc

The order and inventory back office for the shop. It keeps customers, products and stock, orders, payments
and refunds in one JSON file and exposes them through a command layer and a small CLI.

Python 3.10 or newer, standard library only. There is nothing to install.

## Running it

    python -m ordersvc --store shop.json create_customer name="Ada" email=ada@example.com
    python -m ordersvc --store shop.json create_product sku=MUG-1 name=Mug price_cents=1250 on_hand=40
    python -m ordersvc --store shop.json create_order customer_id=1
    python -m ordersvc --store shop.json add_line order_id=1 sku=MUG-1 quantity=2
    python -m ordersvc --store shop.json place_order order_id=1
    python -m ordersvc --store shop.json pay_order order_id=1
    python -m ordersvc --store shop.json sales_summary

Each call prints a JSON envelope, `{"ok": true, "result": ...}` or `{"ok": false, "error": {...}}`, and exits
with 0 or 1. `python -m ordersvc --store shop.json --help` lists the commands.

From Python, build a `Service` and call `handlers.handle(svc, {"command": "...", ...})`, or call the service
functions directly (`orders.place_order(svc, order_id)`).

## Layout

    ordersvc/
      handlers.py       command dispatch, the envelope, one save per command
      cli.py            argument parsing around handlers
      orders.py         order lifecycle: draft, placed, paid, shipped, delivered, cancelled
      pricing.py        discounts, tax, shipping
      payments.py       charging an order (the gateway is a fake)
      refunds.py        refunding a paid order
      inventory.py      products, on-hand and reserved stock
      customers.py      customer records and tiers
      reports.py        sales summary, low stock
      exports.py        CSV for accounting
      importer.py       bulk product import
      invoices.py       text invoices
      notifications.py  outbox of customer messages
      maintenance.py    purge old drafts, consistency check
      search.py         support lookups
      audit.py          audit trail
      store.py          JSON file persistence
      service.py        the context passed to every function
    tests/              unit tests

## Tests

    python -m unittest discover -s tests

Run it from this folder.

## Notes for contributors

- Orders go draft, placed, paid, shipped, delivered. Stock is reserved when an order is placed.
- The handler layer owns saving and rollback. Service functions only change the in-memory data.
- Add a test next to the module you change. The suite takes under a second.
