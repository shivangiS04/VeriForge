# Paginate the product listing endpoint

| Field | Value |
| --- | --- |
| **Task ID** | `VF-PRODUCT-PAGINATION-c33fe4a6` |
| **Category** | api_enhancement |
| **Difficulty** | medium |
| **Estimated scope** | ~60 added lines across 2 files |
| **Relevant modules** | `shopcart/catalog.py`, `shopcart/api.py` |
| **Starting repository** | `shopcart` at commit `33b3f51063fc1deaea09c4896d10cad56d471464` |
| **Repository content hash** | `5b160a8bf5ab7a42b5e7dc01f598fcb2ff4f73558e8e2c853d7a4d124f5ca0ce` |

## Problem

`GET /api/products` in `shopcart/api.py` calls `Catalog.list_products` and serialises the entire catalog in one response - the docstring in `shopcart/catalog.py` even notes that it "returns the whole catalog in one response". Add offset pagination driven by `page` and `per_page` query parameters, with pagination metadata in the response, while keeping the existing `category` filter and the existing `products` key working.

## Business context

The catalog is small today but merchandising is importing supplier feeds that will take it past ten thousand SKUs. Mobile clients already time out on large category pages, and the API has no way to express "give me the next slice". Pagination is a prerequisite for the infinite-scroll storefront and for the partner export job.

## Current behaviour

`GET /api/products` returns `{"products": [...]}` containing every product, sorted by sku, optionally filtered by `?category=`. There are no `page` or `per_page` parameters and no pagination metadata; unknown query parameters are silently ignored.

## Required behaviour

The endpoint returns at most `per_page` products (default 20, hard cap 100) for the requested `page` (default 1), alongside a `pagination` object describing the slice. Paging through every page reassembles the full, duplicate-free catalog in stable sku order. Malformed parameters are rejected with HTTP 422.

## Functional requirements

- Accept `page` and `per_page` query parameters on the product listing endpoint.
- Default `page` to 1 and `per_page` to 20 when absent or empty.
- Clamp `per_page` to a maximum of 100 rather than failing.
- Reject non-integer or below-1 values for either parameter with a `ValidationError` (HTTP 422) carrying `field` and a machine-readable `reason`.
- Return a `pagination` object with `page`, `per_page`, `total`, `total_pages`, `has_next` and `has_prev`.
- `total` counts all products matching the filter, not just the current page; `total_pages` is the ceiling of `total / per_page` and is 0 when there are no matches.
- Preserve the stable sku ordering so pages never overlap or skip entries.
- A page past the last page returns an empty `products` list with `has_next` false, not an error.
- `category` must compose with pagination.
- Expose the paging slice on the catalog itself (items plus total count) so the HTTP layer does not reach into private state.

## Non-functional requirements

- No new dependencies.
- Slicing must not load or copy the catalog more than once per request.
- The default response must remain backwards compatible for existing clients that only read `products`.

## Acceptance criteria

- `GET /api/products` returns pagination metadata `{page: 1, per_page: 20, total: 12, total_pages: 1, has_next: false, has_prev: false}`.
- The `products` key is still present and still lists all 12 seeded products by default.
- `?per_page=5` returns 5 products and `total_pages == 3`.
- `?per_page=5&page=1` has `has_next` true and `has_prev` false.
- Pages 1 and 2 at `per_page=5` share no skus; page 3 holds the remaining 2 and has `has_next` false, `has_prev` true.
- Concatenating all three pages yields 12 unique skus in sorted order.
- `?page=99&per_page=5` returns an empty list with `has_next` false.
- `per_page` of 0, -5, abc or 2.5 and `page` of 0, -1 or abc all return 422 with `error == "validation_error"`.
- `?per_page=500` reports `per_page == 100`.
- `?category=digital&per_page=1` reports `total == 2`, `total_pages == 2` and returns `["SKU-COURSE"]`.
- `?category=nope` reports `total == 0`, `total_pages == 0` and no next/prev.
- `catalog.page_products(page=2, per_page=4)` returns the 5th-8th products and the total count.
- Two identical requests return identical JSON.
- The pre-existing test suite continues to pass unchanged.

## Constraints

- Keep the change to `shopcart/catalog.py` and `shopcart/api.py`.
- Do not remove or rename the `products` response key.
- Do not change `list_products`' existing signature or ordering.
- Offset pagination only - cursor pagination is out of scope.

## Technical assumptions

- The catalog is an in-memory dict, so slicing in Python is acceptable.
- Page numbers are 1-based.

## How your work will be tested

- Metadata assertions for the default request and for several page sizes.
- A test proving all pages reassemble the catalog without duplicates or gaps.
- Parameterised 422 tests for malformed `page` and `per_page` values.
- A clamp test for an over-large `per_page`.
- Composition tests with the `category` filter, including a no-match filter.
- A repeatability assertion on identical requests.

---
Grounded in: `shopcart/catalog.py::Catalog.list_products`, `shopcart/api.py::list_products`

_Prose source: deterministic-template (offline, no model call). A hidden acceptance suite will be executed against your
patch; it asserts observable behaviour only._
