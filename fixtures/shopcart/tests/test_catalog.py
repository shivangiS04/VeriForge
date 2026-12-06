import pytest

from shopcart.catalog import Catalog
from shopcart.models import NotFoundError


def test_catalog_is_seeded():
    assert len(Catalog().list_products()) == 12


def test_get_known_sku():
    assert Catalog().get("SKU-MUG").unit_price_cents == 1299


def test_get_unknown_sku_raises():
    with pytest.raises(NotFoundError):
        Catalog().get("SKU-NOPE")


def test_filter_by_category():
    skus = [p.sku for p in Catalog().list_products(category="digital")]
    assert skus == ["SKU-COURSE", "SKU-EBOOK"]


def test_products_endpoint(client):
    body = client.get("/api/products").get_json()
    assert len(body["products"]) == 12


def test_product_endpoint_404(client):
    assert client.get("/api/products/SKU-NOPE").status_code == 404
