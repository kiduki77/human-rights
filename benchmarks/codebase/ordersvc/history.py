"""Stock history, read back from the audit trail."""

from . import audit, inventory

STOCK_ACTIONS = {
    "inventory.received": 1,
    "inventory.released": 0,
    "inventory.reserved": 0,
    "inventory.shipped": -1,
    "inventory.written_off": -1,
}


def stock_history(svc, sku):
    """Movements of on-hand stock for a product, oldest first, with the running level.

    Reservations do not move stock, so they are listed with a change of zero.
    The level starts at what the product held when it was created, which is
    worked out backwards from the current level.
    """
    product = inventory.get_by_sku(svc, sku)
    moves = []
    for event in audit.events(svc, "product", product["id"]):
        sign = STOCK_ACTIONS.get(event["action"])
        if sign is None:
            continue
        quantity = event["details"]["quantity"]
        moves.append({"at": event["at"], "action": event["action"], "change": sign * quantity})
    level = product["on_hand"] - sum(move["change"] for move in moves)
    for move in moves:
        level += move["change"]
        move["on_hand"] = level
    return moves
