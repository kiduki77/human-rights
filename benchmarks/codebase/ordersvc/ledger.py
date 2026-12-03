"""A running ledger of money in and out, built from payments and refunds.

Payments count as positive entries and refunds as negative ones. Nothing is
stored: the ledger is derived each time, so it cannot drift from the records.
"""

from .clock import DAY


def entries(svc):
    found = []
    for payment in svc.store.collection("payments").values():
        found.append(
            {
                "at": payment["created_at"],
                "kind": "payment",
                "order_id": payment["order_id"],
                "amount_cents": payment["amount_cents"],
            }
        )
    for refund in svc.store.collection("refunds").values():
        found.append(
            {
                "at": refund["created_at"],
                "kind": "refund",
                "order_id": refund["order_id"],
                "amount_cents": -refund["amount_cents"],
            }
        )
    return sorted(found, key=lambda e: (e["at"], e["kind"], e["order_id"]))


def balance(svc):
    return sum(entry["amount_cents"] for entry in entries(svc))


def day_of(timestamp):
    return timestamp // DAY


def by_day(svc):
    """Net money per day, keyed by whole days since the epoch."""
    totals = {}
    for entry in entries(svc):
        day = day_of(entry["at"])
        totals[day] = totals.get(day, 0) + entry["amount_cents"]
    return totals


def for_order(svc, order_id):
    return [entry for entry in entries(svc) if entry["order_id"] == order_id]


def running(svc):
    """Entries with the balance after each one."""
    total = 0
    rows = []
    for entry in entries(svc):
        total += entry["amount_cents"]
        rows.append(dict(entry, balance_cents=total))
    return rows
