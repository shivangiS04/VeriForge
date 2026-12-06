"""VeriForge acceptance tests - VF-DIGITAL-SHIPPING-f1536549

GENERATED ARTEFACT. These tests are derived from the task's acceptance criteria and
exercise observable behaviour only (HTTP responses, returned values, persisted state).
They must FAIL on the unmodified repository and PASS on the reference implementation.

recipe: digital_shipping
category: edge_case_handling
"""

from shopcart.models import CartItem
from shopcart.pricing import FREE_SHIPPING_THRESHOLD_CENTS, price_cart, shipping_cents


def _add(client, cart_id, sku, qty=1):
    return client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": qty})


def _quote(client, cart_id):
    return client.get(f"/api/carts/{cart_id}/quote").get_json()


# --- digital-only orders ship free ----------------------------------------------
def test_digital_only_cart_pays_no_shipping(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 1)
    assert _quote(client, cart_id)["shipping_cents"] == 0


def test_digital_only_total_excludes_shipping(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 1)
    body = _quote(client, cart_id)
    assert body["total_cents"] == body["subtotal_cents"] + body["tax_cents"]


def test_several_digital_lines_still_ship_free(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 2)
    _add(client, cart_id, "SKU-COURSE", 1)
    assert _quote(client, cart_id)["shipping_cents"] == 0


def test_digital_only_unit_level():
    items = [CartItem("SKU-EBOOK", 1, 1800, digital=True)]
    assert price_cart(items)["shipping_cents"] == 0


# --- mixed carts are charged on the physical portion ----------------------------
def test_mixed_cart_pays_shipping_for_the_physical_part(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 1)
    _add(client, cart_id, "SKU-MUG", 1)
    assert _quote(client, cart_id)["shipping_cents"] == 599


def test_threshold_is_assessed_on_the_physical_subtotal(client, cart_id):
    """Order value clears the free-shipping threshold, the physical part does not."""
    _add(client, cart_id, "SKU-COURSE", 1)   # 7900, digital
    _add(client, cart_id, "SKU-MUG", 1)      # 1299, physical
    body = _quote(client, cart_id)
    assert body["subtotal_cents"] >= FREE_SHIPPING_THRESHOLD_CENTS
    assert body["shipping_cents"] == 599


def test_mixed_cart_with_a_large_physical_part_ships_free(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 1)
    _add(client, cart_id, "SKU-KEYBOARD", 1)  # 12900, physical
    assert _quote(client, cart_id)["shipping_cents"] == 0


# --- boundaries -----------------------------------------------------------------
def test_physical_subtotal_exactly_at_the_threshold_ships_free():
    items = [
        CartItem("SKU-EBOOK", 1, 1800, digital=True),
        CartItem("SKU-PHYS", 1, FREE_SHIPPING_THRESHOLD_CENTS),
    ]
    assert price_cart(items)["shipping_cents"] == 0


def test_physical_subtotal_one_cent_below_the_threshold_pays_shipping():
    items = [
        CartItem("SKU-EBOOK", 1, 1800, digital=True),
        CartItem("SKU-PHYS", 1, FREE_SHIPPING_THRESHOLD_CENTS - 1),
    ]
    assert price_cart(items)["shipping_cents"] == 599


def test_empty_cart_pays_no_shipping(client, cart_id):
    assert _quote(client, cart_id)["shipping_cents"] == 0


def test_cheap_physical_item_still_pays_shipping(client, cart_id):
    _add(client, cart_id, "SKU-STICKERS", 1)
    assert _quote(client, cart_id)["shipping_cents"] == 599


# --- checkout and persistence ---------------------------------------------------
def test_digital_only_order_is_persisted_without_shipping(client, cart_id):
    _add(client, cart_id, "SKU-COURSE", 1)
    order = client.post(f"/api/carts/{cart_id}/checkout").get_json()
    assert order["shipping_cents"] == 0
    assert order["total_cents"] == order["subtotal_cents"] + order["tax_cents"]


# --- regression: physical-only pricing and response shape are unchanged ---------
def test_physical_only_cart_is_unchanged(client, cart_id):
    _add(client, cart_id, "SKU-MUG", 1)
    assert _quote(client, cart_id) == {
        "subtotal_cents": 1299,
        "shipping_cents": 599,
        "tax_cents": 110,
        "total_cents": 2008,
    }


def test_shipping_cents_single_argument_contract_is_preserved():
    assert shipping_cents(1000) == 599
    assert shipping_cents(FREE_SHIPPING_THRESHOLD_CENTS) == 0
    assert shipping_cents(0) == 0


def test_cart_item_defaults_to_physical():
    assert CartItem("SKU-X", 1, 100).digital is False


def test_cart_line_response_shape_is_unchanged(client, cart_id):
    body = _add(client, cart_id, "SKU-MUG", 1).get_json()
    assert set(body["items"][0]) == {"sku", "quantity", "unit_price_cents", "line_total_cents"}
