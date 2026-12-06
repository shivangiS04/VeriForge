# Fix oversell: reservations ignore units already reserved

| Field | Value |
| --- | --- |
| **Task ID** | `VF-INVENTORY-OVERSELL-6ee11f60` |
| **Category** | bug_fix |
| **Difficulty** | medium |
| **Estimated scope** | ~12 changed lines in 1 file |
| **Relevant modules** | `shopcart/inventory.py` |
| **Starting repository** | `shopcart` at commit `d6459427dfa2224892fad1467481316482380cbd` |
| **Repository content hash** | `5b160a8bf5ab7a42b5e7dc01f598fcb2ff4f73558e8e2c853d7a4d124f5ca0ce` |

## Problem

`Inventory.reserve` in `shopcart/inventory.py` guards against overselling by comparing the requested quantity against `on_hand(sku)`. `on_hand` is the physical stock count and takes no account of units already reserved by other in-flight carts. Two carts can therefore each reserve the same units: the reserved total grows past the on-hand count, `available()` turns negative, and both carts can check out and drive physical stock below zero. Diagnose and fix the defect, and add the regression coverage that should have caught it.

## Business context

Warehouse operations reported three oversold SKUs during a flash sale: the storefront accepted more units than existed, orders were confirmed, and the fulfilment team had to cancel and refund customers by hand. The reservation model exists precisely to prevent this, so the invariant "reserved never exceeds on-hand" has to hold.

## Current behaviour

`reserve(sku, quantity)` raises `OutOfStockError` only when `quantity > on_hand(sku)`. With 5 units on hand, reserving 3 twice succeeds: `reserved` becomes 6, `available()` returns -1, and `POST /api/carts/.../items` returns 200 for both carts. Committing both reservations leaves `on_hand` at -1.

## Required behaviour

A reservation succeeds only when the requested quantity is less than or equal to `available(sku)` (on-hand minus already reserved). Otherwise `OutOfStockError` is raised - surfacing as HTTP 409 - and its details report the units actually available. `available()` and `reserved()` must respect their invariants at all times: `0 <= reserved <= on_hand` and `available >= 0`.

## Functional requirements

- Compare the requested quantity against available stock, not on-hand stock.
- Preserve the existing positivity check and its `ValidationError`.
- Keep raising `OutOfStockError` so the API layer still answers 409.
- Include `available` (and keep `requested`) in the error details so clients can show how many units remain.
- Reserving exactly the remaining units must still succeed.
- Released units must become reservable again.
- After `commit`, subsequent reservations must respect the reduced on-hand count.

## Non-functional requirements

- The fix must not change the public signatures of `reserve`, `release` or `commit`.
- No locking primitives or new dependencies - this is a logic defect, not a threading one.

## Acceptance criteria

- With 5 units on hand, reserving 3 then 3 raises `OutOfStockError`.
- After that failed attempt `available()` is still 2 and never negative.
- `reserved` never exceeds `on_hand` after any sequence of reservations.
- Reserving 3 then 2 of 5 units succeeds and leaves `available() == 0`.
- Releasing 2 units allows a further reservation of 2.
- After committing 2 of 5 units, reserving 4 fails and reserving 3 succeeds.
- `OutOfStockError.details["available"]` reports the remaining units.
- Two carts each adding 2 units of a 3-unit SKU produce 200 then 409 (`error == "out_of_stock"`).
- `GET /api/inventory` never reports negative availability.
- Checkout cannot drive `on_hand` below zero.
- The pre-existing test suite continues to pass unchanged.

## Constraints

- Confine the change to `shopcart/inventory.py`.
- Do not change the HTTP status code used for stock failures.
- Do not remove existing error detail keys.
- Do not alter the seeded stock levels.

## Technical assumptions

- Reservations are soft holds that are released or committed explicitly.
- The store is single-process and in-memory; no distributed locking is in scope.

## How your work will be tested

- A regression test that reproduces the oversell on the unmodified code.
- Invariant tests for `available >= 0` and `reserved <= on_hand`.
- Boundary tests for reserving exactly the remaining units, after release and after commit.
- An assertion on the error payload's `available` count.
- End-to-end API tests covering the two-cart race and the negative-stock checkout.

---
Grounded in: `shopcart/inventory.py::Inventory.reserve`, `shopcart/inventory.py::Inventory.available`

_Prose source: deterministic-template (offline, no model call). A hidden acceptance suite will be executed against your
patch; it asserts observable behaviour only._
