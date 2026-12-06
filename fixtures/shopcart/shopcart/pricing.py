"""Price, tax and shipping computation."""

from __future__ import annotations

from typing import Dict, List

from .models import CartItem

TAX_RATE_BPS = 850          # 8.50% sales tax, in basis points
FLAT_SHIPPING_CENTS = 599
FREE_SHIPPING_THRESHOLD_CENTS = 7500


def subtotal_cents(items: List[CartItem]) -> int:
    """Sum of all line totals."""
    return sum(item.line_total_cents for item in items)


def tax_cents(taxable_base_cents: int) -> int:
    """Sales tax on the taxable base, rounded half-up to the nearest cent."""
    if taxable_base_cents <= 0:
        return 0
    return (taxable_base_cents * TAX_RATE_BPS + 5000) // 10000


def shipping_cents(subtotal: int) -> int:
    """Flat-rate shipping, waived above the free-shipping threshold.

    Shipping is derived from order value only.
    """
    if subtotal <= 0:
        return 0
    if subtotal >= FREE_SHIPPING_THRESHOLD_CENTS:
        return 0
    return FLAT_SHIPPING_CENTS


def price_cart(items: List[CartItem]) -> Dict[str, int]:
    """Produce the full price breakdown for a list of cart items."""
    subtotal = subtotal_cents(items)
    shipping = shipping_cents(subtotal)
    tax = tax_cents(subtotal)
    return {
        "subtotal_cents": subtotal,
        "shipping_cents": shipping,
        "tax_cents": tax,
        "total_cents": subtotal + shipping + tax,
    }
