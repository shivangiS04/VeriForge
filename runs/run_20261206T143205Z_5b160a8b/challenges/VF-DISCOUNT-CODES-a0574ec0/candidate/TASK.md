# Support discount codes during pricing and checkout

| Field | Value |
| --- | --- |
| **Task ID** | `VF-DISCOUNT-CODES-a0574ec0` |
| **Category** | feature_implementation |
| **Difficulty** | medium |
| **Estimated scope** | ~95 added lines across 6 files (1 new module) |
| **Relevant modules** | `shopcart/pricing.py`, `shopcart/cart.py`, `shopcart/checkout.py`, `shopcart/models.py`, `shopcart/api.py` |
| **Starting repository** | `shopcart` at commit `d6459427dfa2224892fad1467481316482380cbd` |
| **Repository content hash** | `5b160a8bf5ab7a42b5e7dc01f598fcb2ff4f73558e8e2c853d7a4d124f5ca0ce` |

## Problem

`shopcart/pricing.py` prices a cart from its line items only: `price_cart(items)` derives shipping and tax straight from the subtotal and there is no way to express a promotional discount. Add first-class discount-code support so that a code can be applied when a cart is quoted (`GET /api/carts/<cart_id>/quote`) and when an order is placed (`POST /api/carts/<cart_id>/checkout`), with the discount recorded on the persisted order.

## Business context

Marketing runs seasonal promotions and welcome offers. Today those codes are honoured manually by support staff after the order is placed, which produces mismatched totals between the storefront, the order record and the payment capture. The pricing engine has to become the single source of truth for a discounted total.

## Current behaviour

`price_cart(items)` returns `subtotal_cents`, `shipping_cents`, `tax_cents` and `total_cents`. `CartService.quote` and `CheckoutService.place_order` take no discount argument, and `Order` in `shopcart/models.py` has no discount field. Shipping is waived at or above 7500 cents of subtotal and tax is 850 basis points of the subtotal.

## Required behaviour

A caller may supply a discount code. Valid codes reduce the subtotal; shipping and tax are then derived from the *discounted* amount. Invalid codes are rejected with HTTP 422 and a machine-readable reason, and no order is created. Callers that supply no code see exactly today's behaviour and response shape.

## Functional requirements

- Introduce a discount registry exposing at least a percentage rule and a fixed-amount rule, each able to carry a minimum-subtotal threshold and an optional expiry date.
- Seed the registry with: WELCOME10 (10% off, minimum subtotal 2000 cents), SAVE5 (500 cents off, minimum 1000), TENOFF (1000 cents off, no minimum), BLACKFRIDAY20 (20% off, minimum 5000) and LEGACY2020 (expired on 2020-12-31).
- `price_cart(items, discount_code=None)` must accept an optional code and, when one is given, add `discount_cents` and the canonical `discount_code` to the returned breakdown.
- Percentage discounts round half-up to the nearest cent; the discount is capped at the subtotal so a total can never be negative.
- Shipping and tax must both be computed from `subtotal - discount`.
- Codes are matched case-insensitively after trimming surrounding whitespace.
- Reject a code with a `ValidationError` (HTTP 422) carrying `details.reason` of `unknown_code`, `expired` or `minimum_subtotal_not_met`.
- `GET /api/carts/<cart_id>/quote` must accept a `discount_code` query parameter and `POST /api/carts/<cart_id>/checkout` must accept `discount_code` in the JSON body.
- Persist `discount_cents` and `discount_code` with the order so a stored order can be re-read with its discount intact.

## Non-functional requirements

- No new third-party dependencies.
- Money stays in integer cents throughout; no floating point arithmetic.
- Follow the existing error model: domain failures raise a `ShopCartError` subclass that the API layer translates into a status code.

## Acceptance criteria

- A 4998-cent subtotal with WELCOME10 yields `discount_cents == 500`.
- Tax on that cart is 382 cents (8.5% of the discounted 4498), not 425.
- A 7900-cent cart ships free, but the same cart with WELCOME10 is charged 599 cents of shipping because the discounted subtotal falls below the threshold.
- TENOFF on a 499-cent cart discounts only 499 cents and the total is 0.
- A subtotal of exactly 2000 cents satisfies WELCOME10's minimum.
- `'  save5 '` and `'SAVE5'` produce identical breakdowns.
- Unknown, expired and below-minimum codes raise a validation error whose `details.reason` is `unknown_code`, `expired` and `minimum_subtotal_not_met`.
- `price_cart(items)` with no code returns exactly the four pre-existing keys.
- A checkout with BLACKFRIDAY20 on a 5999-cent cart stores `discount_cents == 1200` and the discount survives a re-read of the order.
- A checkout with an invalid code returns 422 and creates no order.
- The pre-existing test suite continues to pass unchanged.

## Constraints

- Keep the change inside `shopcart/`; do not restructure the package.
- Do not change the existing response keys or their meanings.
- Do not alter the tax rate or the free-shipping threshold constants.
- Only one code may be applied per cart - stacking is out of scope.

## Technical assumptions

- Expiry is evaluated against the system date; LEGACY2020 is therefore always expired.
- The discount registry is static configuration - no persistence or admin API needed.
- Discounts apply to the whole cart, not to individual lines.

## How your work will be tested

- Unit tests over the pricing function for percentage, fixed, rounding, capping and threshold-ordering behaviour.
- Negative tests for unknown, expired, blank and below-minimum codes.
- HTTP tests for the quote and checkout endpoints, including the 422 path and the absence of a persisted order on failure.
- A regression assertion that the no-code breakdown is byte-identical to today's.

---
Grounded in: `shopcart/pricing.py::price_cart`, `shopcart/cart.py::CartService.quote`, `shopcart/checkout.py::CheckoutService.place_order`, `shopcart/models.py::Order`

_Prose source: deterministic-template (offline, no model call). A hidden acceptance suite will be executed against your
patch; it asserts observable behaviour only._
