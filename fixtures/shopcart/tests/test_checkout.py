def test_checkout_creates_order(client, cart_id):
    client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-HOODIE", "quantity": 1})
    resp = client.post(f"/api/carts/{cart_id}/checkout")
    assert resp.status_code == 201
    order = resp.get_json()
    assert order["subtotal_cents"] == 5999
    assert order["status"] == "CONFIRMED"
    assert order["order_id"].startswith("ord_")


def test_checkout_empty_cart_rejected(client, cart_id):
    assert client.post(f"/api/carts/{cart_id}/checkout").status_code == 422


def test_checkout_commits_stock(client, cart_id):
    client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-LAMP", "quantity": 1})
    client.post(f"/api/carts/{cart_id}/checkout")
    assert client.get("/api/inventory").get_json()["SKU-LAMP"]["on_hand"] == 2


def test_order_is_persisted_and_retrievable(client, cart_id):
    client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-MUG", "quantity": 1})
    order_id = client.post(f"/api/carts/{cart_id}/checkout").get_json()["order_id"]
    assert client.get(f"/api/orders/{order_id}").get_json()["order_id"] == order_id


def test_unknown_order_404(client):
    assert client.get("/api/orders/ord_missing").status_code == 404


def test_health(client):
    assert client.get("/health").get_json()["status"] == "ok"
