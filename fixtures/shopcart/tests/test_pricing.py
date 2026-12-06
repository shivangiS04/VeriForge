from shopcart.models import CartItem
from shopcart.pricing import price_cart, shipping_cents, subtotal_cents, tax_cents


def test_subtotal_adds_line_totals():
    items = [CartItem("A", 2, 1000), CartItem("B", 1, 250)]
    assert subtotal_cents(items) == 2250


def test_tax_rounds_half_up():
    assert tax_cents(1000) == 85
    assert tax_cents(0) == 0


def test_shipping_is_flat_below_threshold():
    assert shipping_cents(1000) == 599


def test_shipping_free_at_threshold():
    assert shipping_cents(7500) == 0


def test_price_cart_breakdown():
    breakdown = price_cart([CartItem("A", 1, 1000)])
    assert breakdown == {
        "subtotal_cents": 1000,
        "shipping_cents": 599,
        "tax_cents": 85,
        "total_cents": 1684,
    }
