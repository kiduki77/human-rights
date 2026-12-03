"""Order pricing. Pure functions: lines and a customer tier in, amounts out."""

from .money import bps_of

TIER_DISCOUNT_BPS = {"standard": 0, "silver": 200, "gold": 500}

TAX_BPS = 825

SHIPPING_CENTS = 500
FREE_SHIPPING_THRESHOLD_CENTS = 10_000


def line_total(line):
    return line["quantity"] * line["unit_price_cents"]


def subtotal_of(lines):
    return sum(line_total(line) for line in lines)


def price_order(lines, tier):
    """Return the amounts for a set of order lines.

    The tier discount comes off the subtotal, tax is charged on what is left,
    and shipping is added last. Shipping is free for large orders; the
    threshold is judged on the subtotal as listed, before any discount.
    """
    subtotal = subtotal_of(lines)
    discount = bps_of(subtotal, TIER_DISCOUNT_BPS[tier])
    taxable = subtotal - discount
    tax = bps_of(taxable, TAX_BPS)
    if subtotal == 0 or subtotal >= FREE_SHIPPING_THRESHOLD_CENTS:
        shipping = 0
    else:
        shipping = SHIPPING_CENTS
    return {
        "subtotal_cents": subtotal,
        "discount_cents": discount,
        "tax_cents": tax,
        "shipping_cents": shipping,
        "total_cents": taxable + tax + shipping,
    }
