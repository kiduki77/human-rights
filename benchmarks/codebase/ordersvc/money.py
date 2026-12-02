"""Money helpers. Amounts are integer cents everywhere; floats never touch money."""

import re

_AMOUNT = re.compile(r"^(\d+)(?:\.(\d{1,2}))?$")


def div_round_half_up(numerator, denominator):
    """Integer division that rounds halves up. Operands must be non-negative."""
    if denominator <= 0 or numerator < 0:
        raise ValueError("div_round_half_up needs numerator >= 0 and denominator > 0")
    return (2 * numerator + denominator) // (2 * denominator)


def bps_of(amount_cents, bps):
    """``bps`` basis points (1/100 of a percent) of an amount."""
    return div_round_half_up(amount_cents * bps, 10_000)


def format_cents(cents):
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}${cents // 100}.{cents % 100:02d}"


def parse_cents(text):
    """Parse '12', '12.5' or '12.50' into cents."""
    match = _AMOUNT.match(str(text).strip())
    if not match:
        raise ValueError(f"not an amount: {text!r}")
    whole, frac = match.groups()
    return int(whole) * 100 + int((frac or "0").ljust(2, "0"))


def is_cents(value):
    return isinstance(value, int) and not isinstance(value, bool)
