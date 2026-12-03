def refund_cents(amount_cents, percent):
    """Cents to refund for `percent` of a line, rounded half up."""
    return (amount_cents * percent + 50) // 100


def within_window(days_since_order, window_days=30):
    return days_since_order <= window_days
