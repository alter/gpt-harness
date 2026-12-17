# money.py
from decimal import Decimal


def to_cents(amount: str) -> int:
    value = Decimal(amount)
    if value < 0:
        raise ValueError("amount must not be negative")
    return int(value * 100)
