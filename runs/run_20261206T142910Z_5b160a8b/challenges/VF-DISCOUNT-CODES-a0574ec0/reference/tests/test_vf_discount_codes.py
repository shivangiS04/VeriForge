"""VeriForge acceptance tests - VF-DISCOUNT-CODES-a0574ec0

GENERATED ARTEFACT. These tests are derived from the task's acceptance criteria and
exercise observable behaviour only (HTTP responses, returned values, persisted state).
They must FAIL on the unmodified repository and PASS on the reference implementation.

recipe: discount_codes
category: feature_implementation
"""

import pytest

from shopcart.models import CartItem, ValidationError
from shopcart.pricing import price_cart


def _items(*pairs):
    return [CartItem(sku, qty, price) for sku, qty, price in pairs]


def _add(client, cart_id, sku, qty=1):
    return client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": qty})


# --- functional: percentage and fixed discounts ---------------------------------
def test_percentage_discount_applied_to_subtotal():
    # 2 x 2499 = 4998; 10% rounded half-up = 500
    breakdown = price_cart(_items(("SKU-TSHIRT", 2, 2499)), discount_code="WELCOME10")
    assert breakdown["subtotal_cents"] == 4998
    assert breakdown["discount_cents"] == 500
    assert breakdown["discount_code"] == "WELCOME10"


def test_fixed_discount_applied_to_subtotal():
    breakdown = price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="SAVE5")
    assert breakdown["discount_cents"] == 500


def test_tax_is_charged_on_the_discounted_base():
    breakdown = price_cart(_items(("SKU-TSHIRT", 2, 2499)), discount_code="WELCOME10")
    # taxable base 4498 -> 8.5% half-up = 382
    assert breakdown["tax_cents"] == 382
    assert breakdown["total_cents"] == 4498 + breakdown["shipping_cents"] + 382


def test_total_equals_discounted_subtotal_plus_shipping_and_tax():
    breakdown = price_cart(_items(("SKU-HOODIE", 1, 5999)), discount_code="BLACKFRIDAY20")
    expected = (
        breakdown["subtotal_cents"]
        - breakdown["discount_cents"]
        + breakdown["shipping_cents"]
        + breakdown["tax_cents"]
    )
    assert breakdown["total_cents"] == expected


# --- boundary conditions --------------------------------------------------------
def test_free_shipping_threshold_uses_the_discounted_subtotal():
    # 7900 qualifies for free shipping, but after a 10% discount 7110 does not.
    plain = price_cart(_items(("SKU-COURSE", 1, 7900)))
    discounted = price_cart(_items(("SKU-COURSE", 1, 7900)), discount_code="WELCOME10")
    assert plain["shipping_cents"] == 0
    assert discounted["shipping_cents"] == 599


def test_discount_is_capped_at_the_subtotal():
    breakdown = price_cart(_items(("SKU-STICKERS", 1, 499)), discount_code="TENOFF")
    assert breakdown["discount_cents"] == 499
    assert breakdown["total_cents"] == 0


def test_minimum_subtotal_boundary_is_inclusive():
    breakdown = price_cart(_items(("SKU-X", 1, 2000)), discount_code="WELCOME10")
    assert breakdown["discount_cents"] == 200


def test_code_is_case_and_whitespace_insensitive():
    a = price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="  save5 ")
    b = price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="SAVE5")
    assert a == b


# --- invalid input --------------------------------------------------------------
def test_unknown_code_is_rejected():
    with pytest.raises(ValidationError) as exc:
        price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="NOPE123")
    assert exc.value.details.get("reason") == "unknown_code"


def test_expired_code_is_rejected():
    with pytest.raises(ValidationError) as exc:
        price_cart(_items(("SKU-HOODIE", 1, 5999)), discount_code="LEGACY2020")
    assert exc.value.details.get("reason") == "expired"


def test_code_below_minimum_subtotal_is_rejected():
    with pytest.raises(ValidationError) as exc:
        price_cart(_items(("SKU-STICKERS", 1, 499)), discount_code="WELCOME10")
    assert exc.value.details.get("reason") == "minimum_subtotal_not_met"


def test_blank_code_is_rejected():
    with pytest.raises(ValidationError):
        price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="   ")


# --- regression: behaviour without a code is unchanged --------------------------
def test_breakdown_without_a_code_is_unchanged():
    assert price_cart(_items(("SKU-X", 1, 1000))) == {
        "subtotal_cents": 1000,
        "shipping_cents": 599,
        "tax_cents": 85,
        "total_cents": 1684,
    }


# --- HTTP surface ---------------------------------------------------------------
def test_quote_endpoint_accepts_a_discount_code(client, cart_id):
    _add(client, cart_id, "SKU-TSHIRT", 2)
    body = client.get(f"/api/carts/{cart_id}/quote?discount_code=WELCOME10").get_json()
    assert body["discount_cents"] == 500
    assert body["total_cents"] == 4498 + body["shipping_cents"] + body["tax_cents"]


def test_quote_endpoint_rejects_invalid_code_with_422(client, cart_id):
    _add(client, cart_id, "SKU-TSHIRT", 2)
    resp = client.get(f"/api/carts/{cart_id}/quote?discount_code=NOPE123")
    assert resp.status_code == 422
    assert resp.get_json()["details"]["reason"] == "unknown_code"


def test_checkout_records_the_discount_on_the_order(client, cart_id):
    _add(client, cart_id, "SKU-HOODIE", 1)
    resp = client.post(f"/api/carts/{cart_id}/checkout", json={"discount_code": "BLACKFRIDAY20"})
    assert resp.status_code == 201
    order = resp.get_json()
    assert order["discount_cents"] == 1200
    assert order["discount_code"] == "BLACKFRIDAY20"
    assert order["total_cents"] == 4799 + order["shipping_cents"] + order["tax_cents"]


def test_persisted_order_retains_the_discount(client, cart_id):
    _add(client, cart_id, "SKU-HOODIE", 1)
    order_id = client.post(
        f"/api/carts/{cart_id}/checkout", json={"discount_code": "SAVE5"}
    ).get_json()["order_id"]
    stored = client.get(f"/api/orders/{order_id}").get_json()
    assert stored["discount_cents"] == 500


def test_checkout_with_invalid_code_does_not_create_an_order(client, cart_id):
    _add(client, cart_id, "SKU-HOODIE", 1)
    resp = client.post(f"/api/carts/{cart_id}/checkout", json={"discount_code": "NOPE123"})
    assert resp.status_code == 422
    assert client.get("/api/orders").get_json()["orders"] == []


def test_quote_is_repeatable(client, cart_id):
    _add(client, cart_id, "SKU-TSHIRT", 2)
    first = client.get(f"/api/carts/{cart_id}/quote?discount_code=WELCOME10").get_json()
    second = client.get(f"/api/carts/{cart_id}/quote?discount_code=WELCOME10").get_json()
    assert first == second
