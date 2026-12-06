"""VeriForge acceptance tests - VF-QUANTITY-VALIDATION-304ba8dc

GENERATED ARTEFACT. These tests are derived from the task's acceptance criteria and
exercise observable behaviour only (HTTP responses, returned values, persisted state).
They must FAIL on the unmodified repository and PASS on the reference implementation.

recipe: quantity_validation
category: data_validation
"""

import pytest

from shopcart.models import ValidationError


def _add(client, cart_id, sku="SKU-MUG", quantity=1):
    return client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": quantity})


def _inventory(client, sku="SKU-MUG"):
    return client.get("/api/inventory").get_json()[sku]


# --- invalid quantities are rejected with 422 -----------------------------------
@pytest.mark.parametrize("bad", [0, -1, -25])
def test_non_positive_quantity_rejected(client, cart_id, bad):
    resp = _add(client, cart_id, quantity=bad)
    assert resp.status_code == 422
    assert resp.get_json()["error"] == "validation_error"


@pytest.mark.parametrize("bad", ["2", 2.5, None, [2], {"n": 2}, True])
def test_non_integer_quantity_rejected(client, cart_id, bad):
    assert _add(client, cart_id, quantity=bad).status_code == 422


def test_quantity_above_line_maximum_rejected(client, cart_id):
    assert _add(client, cart_id, sku="SKU-STICKERS", quantity=100).status_code == 422


# --- boundaries -----------------------------------------------------------------
def test_quantity_of_one_is_accepted(client, cart_id):
    assert _add(client, cart_id, quantity=1).status_code == 200


def test_line_maximum_is_accepted(client, cart_id):
    resp = _add(client, cart_id, sku="SKU-STICKERS", quantity=99)
    assert resp.status_code == 200
    assert resp.get_json()["items"][0]["quantity"] == 99


def test_merged_quantity_beyond_maximum_rejected(client, cart_id):
    assert _add(client, cart_id, sku="SKU-STICKERS", quantity=60).status_code == 200
    assert _add(client, cart_id, sku="SKU-STICKERS", quantity=50).status_code == 422


def test_cart_unchanged_after_rejected_merge(client, cart_id):
    _add(client, cart_id, sku="SKU-STICKERS", quantity=60)
    _add(client, cart_id, sku="SKU-STICKERS", quantity=50)
    body = client.get(f"/api/carts/{cart_id}").get_json()
    assert [i["quantity"] for i in body["items"]] == [60]


# --- side effects: nothing is reserved for a rejected request -------------------
def test_rejected_quantity_reserves_no_inventory(client, cart_id):
    before = _inventory(client)["reserved"]
    _add(client, cart_id, quantity=0)
    assert _inventory(client)["reserved"] == before


def test_rejected_string_quantity_reserves_no_inventory(client, cart_id):
    before = _inventory(client)["available"]
    _add(client, cart_id, quantity="7")
    assert _inventory(client)["available"] == before


def test_rejected_request_leaves_cart_empty(client, cart_id):
    _add(client, cart_id, quantity=-4)
    assert client.get(f"/api/carts/{cart_id}").get_json()["items"] == []


# --- service layer --------------------------------------------------------------
def test_service_raises_validation_error(app):
    carts = app.extensions["shopcart"]["carts"]
    cart = carts.create_cart()
    with pytest.raises(ValidationError):
        carts.add_item(cart.cart_id, "SKU-MUG", 0)


def test_validation_precedes_sku_lookup(app):
    """An invalid quantity is reported as a validation error, not a 404 on the sku."""
    carts = app.extensions["shopcart"]["carts"]
    cart = carts.create_cart()
    with pytest.raises(ValidationError):
        carts.add_item(cart.cart_id, "SKU-DOES-NOT-EXIST", 0)


# --- regression: the valid path is untouched ------------------------------------
def test_default_quantity_is_one(client, cart_id):
    body = client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-MUG"}).get_json()
    assert body["items"][0]["quantity"] == 1


def test_valid_merge_still_accumulates(client, cart_id):
    _add(client, cart_id, quantity=2)
    body = _add(client, cart_id, quantity=3).get_json()
    assert body["items"][0]["quantity"] == 5


def test_missing_sku_still_422(client, cart_id):
    assert client.post(f"/api/carts/{cart_id}/items", json={}).status_code == 422
