def total_cents(items):
    """items: list of (unit_price_cents, quantity)."""
    return sum(price * qty for price, qty in items)
