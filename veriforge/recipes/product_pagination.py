"""Recipe: paginate the product listing endpoint."""

from __future__ import annotations

from typing import List, Optional

from ..models import GeneratedTests, PatchOp, RepoContext, TaskSpec
from .base import Binding, Recipe, TEST_HEADER, register

CATALOG_OLD = '''    def categories(self) -> List[str]:
'''

CATALOG_NEW = '''    DEFAULT_PER_PAGE = 20
    MAX_PER_PAGE = 100

    def page_products(
        self,
        category: Optional[str] = None,
        page: int = 1,
        per_page: int = DEFAULT_PER_PAGE,
    ) -> Tuple[List[Product], int]:
        """Return one page of products plus the total number of matches.

        Ordering is the same stable sku ordering used by `list_products`, so paging
        through the catalog never repeats or skips an item.
        """
        items = self.list_products(category=category)
        total = len(items)
        start = (page - 1) * per_page
        return items[start:start + per_page], total

    def categories(self) -> List[str]:
'''

API_OLD = '''@api.get("/api/products")
def list_products():
    """Return catalog products, optionally filtered by category."""
    svc = services()
    category = request.args.get("category")
    products = svc["catalog"].list_products(category=category)
    return jsonify({"products": [p.to_dict() for p in products]})
'''

API_NEW = '''def _positive_int_arg(name: str, default: int, maximum: Optional[int] = None) -> int:
    """Parse a positive integer query argument, clamping at `maximum`."""
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValidationError(
            f"query parameter {name!r} must be an integer",
            field=name, reason="not_an_integer", received=raw,
        )
    if value < 1:
        raise ValidationError(
            f"query parameter {name!r} must be at least 1",
            field=name, reason="below_minimum", received=value,
        )
    if maximum is not None:
        value = min(value, maximum)
    return value


@api.get("/api/products")
def list_products():
    """Return one page of catalog products, optionally filtered by category."""
    svc = services()
    catalog = svc["catalog"]
    category = request.args.get("category")
    page = _positive_int_arg("page", 1)
    per_page = _positive_int_arg("per_page", catalog.DEFAULT_PER_PAGE, catalog.MAX_PER_PAGE)
    products, total = catalog.page_products(category=category, page=page, per_page=per_page)
    total_pages = (total + per_page - 1) // per_page
    return jsonify({
        "products": [p.to_dict() for p in products],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1 and total > 0,
        },
    })
'''

TESTS = '''import pytest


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
'''


@register
class ProductPaginationRecipe(Recipe):
    recipe_id = "product_pagination"
    category = "api_enhancement"
    difficulty = "medium"
    title = "Paginate the product listing endpoint"
    scope = "~60 added lines across 2 files"
    required_roles = {"catalog": "catalog.py", "api": "api.py"}
    required_anchors = {"catalog": (CATALOG_OLD,), "api": (API_OLD,)}

    def bind(self, ctx: RepoContext) -> Optional[Binding]:
        catalog = next((m.path for m in ctx.source_modules() if m.path.endswith("catalog.py")), None)
        api = next((m.path for m in ctx.source_modules() if m.path.endswith("api.py")), None)
        if not catalog or not api:
            return None
        if not (self.anchored(ctx, catalog, CATALOG_OLD) and self.anchored(ctx, api, API_OLD)):
            return None
        return Binding(
            key="catalog+api",
            paths={"catalog": catalog, "api": api},
            symbols={"list_products": "Catalog.list_products", "route": "GET /api/products"},
            facts={"default_per_page": 20, "max_per_page": 100, "catalog_size": 12},
        )

    def spec(self, ctx: RepoContext, b: Binding, task_id: str) -> TaskSpec:
        catalog, api = b.paths["catalog"], b.paths["api"]
        return TaskSpec(
            task_id=task_id,
            title=self.title,
            category=self.category,
            difficulty=self.difficulty,
            problem_statement=(
                f"`GET /api/products` in `{api}` calls `Catalog.list_products` and serialises the "
                f"entire catalog in one response - the docstring in `{catalog}` even notes that it "
                f"\"returns the whole catalog in one response\". Add offset pagination driven by "
                f"`page` and `per_page` query parameters, with pagination metadata in the response, "
                f"while keeping the existing `category` filter and the existing `products` key "
                f"working."
            ),
            business_context=(
                "The catalog is small today but merchandising is importing supplier feeds that will "
                "take it past ten thousand SKUs. Mobile clients already time out on large category "
                "pages, and the API has no way to express \"give me the next slice\". Pagination is "
                "a prerequisite for the infinite-scroll storefront and for the partner export job."
            ),
            existing_behavior=(
                "`GET /api/products` returns `{\"products\": [...]}` containing every product, "
                "sorted by sku, optionally filtered by `?category=`. There are no `page` or "
                "`per_page` parameters and no pagination metadata; unknown query parameters are "
                "silently ignored."
            ),
            expected_behavior=(
                f"The endpoint returns at most `per_page` products (default "
                f"{b.facts['default_per_page']}, hard cap {b.facts['max_per_page']}) for the "
                f"requested `page` (default 1), alongside a `pagination` object describing the "
                f"slice. Paging through every page reassembles the full, duplicate-free catalog in "
                f"stable sku order. Malformed parameters are rejected with HTTP 422."
            ),
            functional_requirements=[
                "Accept `page` and `per_page` query parameters on the product listing endpoint.",
                f"Default `page` to 1 and `per_page` to {b.facts['default_per_page']} when absent "
                f"or empty.",
                f"Clamp `per_page` to a maximum of {b.facts['max_per_page']} rather than failing.",
                "Reject non-integer or below-1 values for either parameter with a "
                "`ValidationError` (HTTP 422) carrying `field` and a machine-readable `reason`.",
                "Return a `pagination` object with `page`, `per_page`, `total`, `total_pages`, "
                "`has_next` and `has_prev`.",
                "`total` counts all products matching the filter, not just the current page; "
                "`total_pages` is the ceiling of `total / per_page` and is 0 when there are no "
                "matches.",
                "Preserve the stable sku ordering so pages never overlap or skip entries.",
                "A page past the last page returns an empty `products` list with `has_next` false, "
                "not an error.",
                "`category` must compose with pagination.",
                "Expose the paging slice on the catalog itself (items plus total count) so the "
                "HTTP layer does not reach into private state.",
            ],
            non_functional_requirements=[
                "No new dependencies.",
                "Slicing must not load or copy the catalog more than once per request.",
                "The default response must remain backwards compatible for existing clients that "
                "only read `products`.",
            ],
            acceptance_criteria=[
                "`GET /api/products` returns pagination metadata "
                "`{page: 1, per_page: 20, total: 12, total_pages: 1, has_next: false, "
                "has_prev: false}`.",
                "The `products` key is still present and still lists all 12 seeded products by "
                "default.",
                "`?per_page=5` returns 5 products and `total_pages == 3`.",
                "`?per_page=5&page=1` has `has_next` true and `has_prev` false.",
                "Pages 1 and 2 at `per_page=5` share no skus; page 3 holds the remaining 2 and has "
                "`has_next` false, `has_prev` true.",
                "Concatenating all three pages yields 12 unique skus in sorted order.",
                "`?page=99&per_page=5` returns an empty list with `has_next` false.",
                "`per_page` of 0, -5, abc or 2.5 and `page` of 0, -1 or abc all return 422 with "
                "`error == \"validation_error\"`.",
                "`?per_page=500` reports `per_page == 100`.",
                "`?category=digital&per_page=1` reports `total == 2`, `total_pages == 2` and "
                "returns `[\"SKU-COURSE\"]`.",
                "`?category=nope` reports `total == 0`, `total_pages == 0` and no next/prev.",
                "`catalog.page_products(page=2, per_page=4)` returns the 5th-8th products and the "
                "total count.",
                "Two identical requests return identical JSON.",
                "The pre-existing test suite continues to pass unchanged.",
            ],
            constraints=[
                f"Keep the change to `{catalog}` and `{api}`.",
                "Do not remove or rename the `products` response key.",
                "Do not change `list_products`' existing signature or ordering.",
                "Offset pagination only - cursor pagination is out of scope.",
            ],
            relevant_modules=[catalog, api],
            grounded_symbols=[f"{catalog}::Catalog.list_products", f"{api}::list_products"],
            estimated_scope=self.scope,
            technical_assumptions=[
                "The catalog is an in-memory dict, so slicing in Python is acceptable.",
                "Page numbers are 1-based.",
            ],
            test_expectations=[
                "Metadata assertions for the default request and for several page sizes.",
                "A test proving all pages reassemble the catalog without duplicates or gaps.",
                "Parameterised 422 tests for malformed `page` and `per_page` values.",
                "A clamp test for an over-large `per_page`.",
                "Composition tests with the `category` filter, including a no-match filter.",
                "A repeatability assertion on identical requests.",
            ],
        )

    def patch(self, ctx: RepoContext, b: Binding) -> List[PatchOp]:
        catalog, api = b.paths["catalog"], b.paths["api"]
        return [
            PatchOp(op="replace_once", path=catalog,
                    old="from typing import Dict, List, Optional",
                    new="from typing import Dict, List, Optional, Tuple"),
            PatchOp(op="replace_once", path=catalog, old=CATALOG_OLD, new=CATALOG_NEW),
            PatchOp(op="replace_once", path=api,
                    old="from __future__ import annotations\n",
                    new="from __future__ import annotations\n\nfrom typing import Optional\n"),
            PatchOp(op="replace_once", path=api, old=API_OLD, new=API_NEW),
        ]

    def tests(self, ctx: RepoContext, b: Binding, task_id: str) -> GeneratedTests:
        src = TEST_HEADER.format(task_id=task_id, recipe=self.recipe_id, category=self.category) + TESTS
        names = [ln.split("(")[0][4:] for ln in src.splitlines() if ln.startswith("def test_")]
        return GeneratedTests(
            path="tests/test_vf_product_pagination.py",
            source=src,
            test_names=names,
            scenario_kinds=["happy_path", "boundary", "invalid_input", "clamping",
                            "composition", "determinism", "backward_compatibility"],
        )
