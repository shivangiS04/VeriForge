# Make order placement idempotent under client retries

| Field | Value |
| --- | --- |
| **Task ID** | `VF-CHECKOUT-IDEMPOTENCY-2a269f7d` |
| **Category** | integration |
| **Difficulty** | hard |
| **Estimated scope** | ~85 changed lines across 4 files, including a schema change |
| **Relevant modules** | `shopcart/checkout.py`, `shopcart/db.py`, `shopcart/models.py`, `shopcart/api.py` |
| **Starting repository** | `shopcart` at commit `d6459427dfa2224892fad1467481316482380cbd` |
| **Repository content hash** | `5b160a8bf5ab7a42b5e7dc01f598fcb2ff4f73558e8e2c853d7a4d124f5ca0ce` |

## Problem

`CheckoutService.place_order` in `shopcart/checkout.py` creates a brand new order on every call - its own docstring says so. `POST /api/carts/<cart_id>/checkout` is therefore unsafe to retry: a client that times out and retries commits stock twice and persists two orders. Worse, because the first call empties the cart, the retry fails with 422 and the client cannot tell whether the original succeeded. Introduce request idempotency keyed on an `Idempotency-Key` header.

## Business context

Payment retries, mobile clients on flaky connections and the partner integration's automatic retry policy all produce duplicate checkout calls. Finance has already had to refund double-charged customers, and support cannot distinguish a genuine second purchase from a retry. An idempotency key is the industry-standard contract for safe retries and is a precondition for the payment-gateway integration.

## Current behaviour

`POST /api/carts/<cart_id>/checkout` ignores request headers. Each call prices the cart, commits inventory, inserts a row into the `orders` table in `shopcart/db.py` and clears the cart, returning 201. The `orders` table has no key column and `OrderStore` offers no way to look an order up by anything other than its own id.

## Required behaviour

When an `Idempotency-Key` header is present, the first request creates the order and returns 201. Any later request with the same key and the same cart returns the stored order with 200 - no new order, no second stock commit, and no 422 even though the cart is now empty. Reusing the key for a different cart is a 409 conflict. Requests without the header behave exactly as they do today.

## Functional requirements

- Read the `Idempotency-Key` request header on the checkout endpoint.
- Persist the key alongside the order and enforce uniqueness at the storage layer for non-null keys.
- Expose a lookup on the order store that resolves a key to its stored order, returning nothing for an unused key.
- Return the stored order with HTTP 200 when a known key is replayed for the same cart; return 201 only when an order is actually created.
- A replay must not commit inventory again and must not insert a second row.
- A replay must succeed even though the first request emptied the cart.
- Trim surrounding whitespace on the key so `' k '` and `'k'` are the same key.
- Reject a blank or whitespace-only key with HTTP 422 and reason `blank_idempotency_key`.
- Reusing a key with a different cart must raise a 409 with `error == "idempotency_conflict"` and must not create an order.
- Requests with no key must keep creating a new order each time.
- An empty cart with a fresh key must still be rejected with 422.

## Non-functional requirements

- No new dependencies; use the existing SQLite connection.
- The uniqueness guarantee must live in the schema, not only in Python.
- The schema change must be additive so existing order rows stay readable.

## Acceptance criteria

- Two identical keyed checkouts return 201 then 200 with the same `order_id`.
- The order store holds exactly one row after a retry.
- Stock for a 3-unit SKU ends at 2, not 1, after a keyed checkout and one retry.
- The retry returns 200 rather than 422 despite the emptied cart.
- A third and fourth retry still return 200 with the original `order_id`.
- The replayed payload repeats the original `subtotal_cents`, `shipping_cents`, `tax_cents` and `total_cents`.
- `'  req-7f3c  '` replays the order created with `'req-7f3c'`.
- Two different keys on two carts create two orders.
- Reusing a key for a second cart returns 409 with `idempotency_conflict` and leaves the store at one row.
- A blank or whitespace-only key returns 422.
- `GET /api/orders/<id>` reports the `idempotency_key` that created the order.
- The store resolves a used key to its order and an unused key to nothing.
- Two unkeyed checkouts on two carts still create two orders.
- A fresh key on an empty cart still returns 422.
- The pre-existing test suite continues to pass unchanged.

## Constraints

- Confine changes to `shopcart/checkout.py`, `shopcart/db.py`, `shopcart/models.py` and `shopcart/api.py`.
- Do not change the success payload's existing fields.
- Do not introduce a cache or external key-value store.
- Key scope is the cart; cross-cart reuse is a conflict, not a new order.

## Technical assumptions

- Keys are opaque client-supplied strings; the server does not generate them.
- Keys never expire within the demo's scope.
- SQLite partial unique indexes are available (SQLite 3.8+).

## How your work will be tested

- Replay tests asserting status codes, identical order ids and a single stored row.
- A side-effect test proving inventory is committed only once.
- A test proving the replay works after the cart has been emptied.
- Conflict tests for key reuse across carts, including the absence of a new order.
- Invalid-input tests for blank keys.
- Persistence tests for the key column and the store lookup.
- Regression tests proving unkeyed behaviour is unchanged.

---
Grounded in: `shopcart/checkout.py::CheckoutService.place_order`, `shopcart/db.py::OrderStore.save`, `shopcart/models.py::Order`, `shopcart/api.py::checkout`

_Prose source: deterministic-template (offline, no model call). A hidden acceptance suite will be executed against your
patch; it asserts observable behaviour only._
