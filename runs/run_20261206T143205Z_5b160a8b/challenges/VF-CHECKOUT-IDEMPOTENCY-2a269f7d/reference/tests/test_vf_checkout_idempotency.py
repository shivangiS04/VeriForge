"""VeriForge acceptance tests - VF-CHECKOUT-IDEMPOTENCY-2a269f7d

GENERATED ARTEFACT. These tests are derived from the task's acceptance criteria and
exercise observable behaviour only (HTTP responses, returned values, persisted state).
They must FAIL on the unmodified repository and PASS on the reference implementation.

recipe: checkout_idempotency
category: integration
"""

import pytest

KEY = "req-7f3c"


def _cart(client):
    return client.post("/api/carts").get_json()["cart_id"]


def _add(client, cart_id, sku="SKU-LAMP", quantity=1):
    return client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": quantity})


def _checkout(client, cart_id, key=None):
    headers = {"Idempotency-Key": key} if key is not None else {}
    return client.post(f"/api/carts/{cart_id}/checkout", headers=headers)


def _store(app):
    return app.extensions["shopcart"]["store"]


# --- replay -------------------------------------------------------------------
def test_retry_returns_the_same_order(client, cart_id):
    _add(client, cart_id)
    first = _checkout(client, cart_id, KEY)
    second = _checkout(client, cart_id, KEY)
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.get_json()["order_id"] == second.get_json()["order_id"]


def test_retry_creates_no_second_order(app, client, cart_id):
    _add(client, cart_id)
    _checkout(client, cart_id, KEY)
    _checkout(client, cart_id, KEY)
    assert _store(app).count() == 1


def test_retry_commits_stock_only_once(client, cart_id):
    _add(client, cart_id, "SKU-LAMP", 1)
    _checkout(client, cart_id, KEY)
    _checkout(client, cart_id, KEY)
    assert client.get("/api/inventory").get_json()["SKU-LAMP"]["on_hand"] == 2


def test_replay_survives_the_emptied_cart(client, cart_id):
    """The first checkout empties the cart; a retry must still succeed, not 422."""
    _add(client, cart_id)
    _checkout(client, cart_id, KEY)
    assert _checkout(client, cart_id, KEY).status_code == 200


def test_third_retry_is_still_a_replay(client, cart_id):
    _add(client, cart_id)
    order_id = _checkout(client, cart_id, KEY).get_json()["order_id"]
    for _ in range(3):
        resp = _checkout(client, cart_id, KEY)
        assert resp.status_code == 200
        assert resp.get_json()["order_id"] == order_id


def test_replayed_payload_matches_the_original_totals(client, cart_id):
    _add(client, cart_id, "SKU-HOODIE", 1)
    first = _checkout(client, cart_id, KEY).get_json()
    second = _checkout(client, cart_id, KEY).get_json()
    for field in ("order_id", "subtotal_cents", "shipping_cents", "tax_cents", "total_cents"):
        assert first[field] == second[field]


def test_key_is_whitespace_insensitive(client, cart_id):
    _add(client, cart_id)
    first = _checkout(client, cart_id, KEY).get_json()["order_id"]
    resp = _checkout(client, cart_id, f"  {KEY}  ")
    assert resp.status_code == 200
    assert resp.get_json()["order_id"] == first


# --- distinct keys and conflicts ------------------------------------------------
def test_a_different_key_creates_a_new_order(app, client):
    for key in ("key-a", "key-b"):
        cart = _cart(client)
        _add(client, cart, "SKU-CABLE", 1)
        assert _checkout(client, cart, key).status_code == 201
    assert _store(app).count() == 2


def test_reusing_a_key_for_another_cart_conflicts(client):
    first, second = _cart(client), _cart(client)
    _add(client, first, "SKU-CABLE", 1)
    _add(client, second, "SKU-CABLE", 1)
    _checkout(client, first, KEY)
    resp = _checkout(client, second, KEY)
    assert resp.status_code == 409
    assert resp.get_json()["error"] == "idempotency_conflict"


def test_conflicting_retry_creates_no_order(app, client):
    first, second = _cart(client), _cart(client)
    _add(client, first, "SKU-CABLE", 1)
    _add(client, second, "SKU-CABLE", 1)
    _checkout(client, first, KEY)
    _checkout(client, second, KEY)
    assert _store(app).count() == 1


# --- invalid input --------------------------------------------------------------
@pytest.mark.parametrize("bad", ["", "   "])
def test_blank_key_is_rejected(client, cart_id, bad):
    _add(client, cart_id)
    assert _checkout(client, cart_id, bad).status_code == 422


# --- persistence ----------------------------------------------------------------
def test_key_is_persisted_with_the_order(client, cart_id):
    _add(client, cart_id)
    order_id = _checkout(client, cart_id, KEY).get_json()["order_id"]
    assert client.get(f"/api/orders/{order_id}").get_json()["idempotency_key"] == KEY


def test_store_can_look_an_order_up_by_key(app, client, cart_id):
    _add(client, cart_id)
    order_id = _checkout(client, cart_id, KEY).get_json()["order_id"]
    assert _store(app).get_by_idempotency_key(KEY)["order_id"] == order_id


def test_unused_key_resolves_to_nothing(app):
    assert _store(app).get_by_idempotency_key("never-used") is None


# --- regression: unkeyed requests keep today's behaviour ------------------------
def test_without_a_key_each_request_creates_an_order(app, client):
    for sku in ("SKU-CABLE", "SKU-SOCKS"):
        cart = _cart(client)
        _add(client, cart, sku, 1)
        assert _checkout(client, cart).status_code == 201
    assert _store(app).count() == 2


def test_empty_cart_still_rejected(client, cart_id):
    assert _checkout(client, cart_id, KEY).status_code == 422
