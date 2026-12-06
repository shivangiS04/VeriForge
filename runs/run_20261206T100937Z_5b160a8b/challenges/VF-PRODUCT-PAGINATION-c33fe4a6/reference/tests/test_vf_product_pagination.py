"""VeriForge acceptance tests - VF-PRODUCT-PAGINATION-c33fe4a6

GENERATED ARTEFACT. These tests are derived from the task's acceptance criteria and
exercise observable behaviour only (HTTP responses, returned values, persisted state).
They must FAIL on the unmodified repository and PASS on the reference implementation.

recipe: product_pagination
category: api_enhancement
"""

import pytest


def _get(client, query=""):
    return client.get(f"/api/products{query}")


def _meta(client, query=""):
    return _get(client, query).get_json()["pagination"]


def _skus(client, query=""):
    return [p["sku"] for p in _get(client, query).get_json()["products"]]


# --- default behaviour ----------------------------------------------------------
def test_default_page_metadata(client):
    assert _meta(client) == {
        "page": 1,
        "per_page": 20,
        "total": 12,
        "total_pages": 1,
        "has_next": False,
        "has_prev": False,
    }


def test_products_key_is_preserved(client):
    body = _get(client).get_json()
    assert "products" in body
    assert len(body["products"]) == 12


# --- paging -----------------------------------------------------------------
def test_per_page_limits_the_payload(client):
    assert len(_skus(client, "?per_page=5")) == 5


def test_total_pages_is_ceiling_division(client):
    assert _meta(client, "?per_page=5")["total_pages"] == 3


def test_has_next_on_first_of_several_pages(client):
    meta = _meta(client, "?per_page=5")
    assert meta["has_next"] is True
    assert meta["has_prev"] is False


def test_second_page_is_disjoint_from_the_first(client):
    first = _skus(client, "?per_page=5&page=1")
    second = _skus(client, "?per_page=5&page=2")
    assert set(first).isdisjoint(second)
    assert len(second) == 5


def test_last_page_is_partial_and_has_no_next(client):
    meta = _meta(client, "?per_page=5&page=3")
    assert len(_skus(client, "?per_page=5&page=3")) == 2
    assert meta["has_next"] is False
    assert meta["has_prev"] is True


def test_all_pages_reassemble_the_catalog_without_duplicates(client):
    collected = []
    for page in (1, 2, 3):
        collected.extend(_skus(client, f"?per_page=5&page={page}"))
    assert len(collected) == 12
    assert len(set(collected)) == 12
    assert collected == sorted(collected)


def test_page_beyond_the_last_is_empty(client):
    assert _skus(client, "?page=99&per_page=5") == []
    assert _meta(client, "?page=99&per_page=5")["has_next"] is False


# --- invalid input --------------------------------------------------------------
@pytest.mark.parametrize("query", [
    "?per_page=0", "?per_page=-5", "?per_page=abc", "?per_page=2.5",
    "?page=0", "?page=-1", "?page=abc",
])
def test_invalid_pagination_arguments_rejected(client, query):
    resp = _get(client, query)
    assert resp.status_code == 422
    assert resp.get_json()["error"] == "validation_error"


def test_per_page_above_the_cap_is_clamped(client):
    assert _meta(client, "?per_page=500")["per_page"] == 100


# --- composition with the existing filter ---------------------------------------
def test_category_filter_composes_with_pagination(client):
    meta = _meta(client, "?category=digital&per_page=1")
    assert meta["total"] == 2
    assert meta["total_pages"] == 2
    assert _skus(client, "?category=digital&per_page=1") == ["SKU-COURSE"]


def test_unknown_category_yields_an_empty_page(client):
    meta = _meta(client, "?category=nope")
    assert meta["total"] == 0
    assert meta["total_pages"] == 0
    assert meta["has_next"] is False
    assert meta["has_prev"] is False


# --- service layer and determinism ----------------------------------------------
def test_catalog_exposes_a_paging_helper(app):
    catalog = app.extensions["shopcart"]["catalog"]
    items, total = catalog.page_products(page=2, per_page=4)
    assert total == 12
    assert [p.sku for p in items] == [p.sku for p in catalog.list_products()][4:8]


def test_pagination_is_repeatable(client):
    assert _get(client, "?per_page=3&page=2").get_json() == _get(client, "?per_page=3&page=2").get_json()
