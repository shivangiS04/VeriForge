import pytest

from shopcart.app import create_app


@pytest.fixture()
def app():
    return create_app(db_path=":memory:")


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def cart_id(client):
    return client.post("/api/carts").get_json()["cart_id"]
