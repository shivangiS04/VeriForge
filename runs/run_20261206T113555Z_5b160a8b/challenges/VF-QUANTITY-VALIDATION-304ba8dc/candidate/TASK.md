# Validate cart item quantities before reserving inventory

| Field | Value |
| --- | --- |
| **Task ID** | `VF-QUANTITY-VALIDATION-304ba8dc` |
| **Category** | data_validation |
| **Difficulty** | easy |
| **Estimated scope** | ~55 added lines in 1 file |
| **Relevant modules** | `shopcart/cart.py` |
| **Starting repository** | `shopcart` at commit `33b3f51063fc1deaea09c4896d10cad56d471464` |
| **Repository content hash** | `5b160a8bf5ab7a42b5e7dc01f598fcb2ff4f73558e8e2c853d7a4d124f5ca0ce` |

## Problem

`CartService.add_item` in `shopcart/cart.py` forwards the caller's `quantity` straight into `Inventory.reserve` without validating it. The only guard is `Inventory.reserve`'s own positivity check, which runs *after* the cart has been fetched and which produces an inventory-flavoured error for what is really a bad request. Non-integer quantities are not rejected at all. Add strict request validation for `POST /api/carts/<cart_id>/items`.

## Business context

The storefront ships a quantity stepper, but partners also call the cart API directly and have sent quantities such as "3", 2.5, 0 and 5000. These create nonsense cart lines, stale inventory reservations that never expire, and warehouse pick lists that cannot be fulfilled. Validation has to happen at the cart boundary, before any inventory is touched.

## Current behaviour

`add_item(cart_id, sku, quantity=1)` loads the cart, looks up the product and immediately calls `inventory.reserve(sku, quantity)`. A quantity of 0 or less surfaces as an inventory validation error; a string or float quantity propagates into the reservation arithmetic; there is no upper bound; and a request rejected downstream can still leave a reservation in place.

## Required behaviour

Quantities are validated at the cart service boundary before the product lookup and before any reservation. Invalid quantities return HTTP 422 with the existing `validation_error` envelope and a machine-readable reason, and leave the cart and the inventory completely unchanged.

## Functional requirements

- Reject any quantity that is not a Python `int`, including numeric strings, floats, `None`, lists and dicts.
- Reject `bool` quantities explicitly - `True` must not be accepted as 1.
- Reject quantities below 1.
- Reject quantities above a documented per-line maximum of 99.
- Reject a request whose merged line total would exceed 99 units, and leave the existing line untouched.
- Validate before the catalog lookup and before `Inventory.reserve`, so a rejected request creates no reservation.
- Raise the existing `ValidationError` so the API layer returns HTTP 422 with `error == "validation_error"`.
- Include a machine-readable `reason` in the error details: `not_an_integer`, `below_minimum`, `above_maximum` or `line_total_above_maximum`.
- An omitted quantity continues to default to 1.

## Non-functional requirements

- No new dependencies and no request-schema framework.
- The per-line maximum must be a named constant, not a literal buried in a branch.

## Acceptance criteria

- `quantity` of 0, -1 or -25 returns 422 with `error == "validation_error"`.
- `quantity` of "2", 2.5, None, [2], {"n": 2} or True returns 422.
- `quantity` of 100 returns 422; 99 is accepted and stored as 99.
- Adding 60 then 50 of the same sku returns 422 and leaves the line at 60.
- A rejected request changes neither `reserved` nor `available` in `GET /api/inventory`.
- A rejected request leaves the cart's `items` empty.
- An invalid quantity combined with an unknown sku raises the validation error, not a not-found error.
- Omitting `quantity` still adds exactly one unit.
- Two valid additions of the same sku still accumulate.
- The pre-existing test suite continues to pass unchanged.

## Constraints

- Confine the change to `shopcart/cart.py`.
- Do not weaken or move `Inventory.reserve`'s own positivity check.
- Do not coerce input types - reject them.
- Do not change the success response shape.

## Technical assumptions

- 99 units per line is the agreed business maximum.
- Validation applies per request line, not to the cart as a whole.

## How your work will be tested

- Parameterised negative tests across non-positive and non-integer quantities.
- Boundary tests at 1, 99 and 100, plus the merged-line boundary.
- Side-effect tests proving no inventory reservation and no cart mutation occur on rejection.
- Ordering test proving validation precedes the sku lookup.
- Regression tests for the default quantity and valid accumulation.

---
Grounded in: `shopcart/cart.py::CartService.add_item`

_Prose source: deterministic-template (offline, no model call). A hidden acceptance suite will be executed against your
patch; it asserts observable behaviour only._
