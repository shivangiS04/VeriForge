def test_add_item_returns_line(client, cart_id):
    body = client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-MUG", "quantity": 2}).get_json()
    assert body["items"][0] == {
        "sku": "SKU-MUG",
        "quantity": 2,
        "unit_price_cents": 1299,
        "line_total_cents": 2598,
    }


def test_add_item_merges_same_sku(client, cart_id):
    client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-MUG", "quantity": 1})
    body = client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-MUG", "quantity": 3}).get_json()
    assert len(body["items"]) == 1
    assert body["items"][0]["quantity"] == 4


def test_add_item_requires_sku(client, cart_id):
    assert client.post(f"/api/carts/{cart_id}/items", json={}).status_code == 422


def test_add_unknown_sku_404(client, cart_id):
    assert client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-NOPE"}).status_code == 404


def test_remove_item(client, cart_id):
    client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-MUG", "quantity": 1})
    body = client.delete(f"/api/carts/{cart_id}/items/SKU-MUG").get_json()
    assert body["items"] == []


def test_unknown_cart_404(client):
    assert client.get("/api/carts/cart_missing").status_code == 404


def test_quote_matches_pricing(client, cart_id):
    client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-KEYBOARD", "quantity": 1})
    assert client.get(f"/api/carts/{cart_id}/quote").get_json()["shipping_cents"] == 0
