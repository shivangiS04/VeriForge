# Stop charging shipping on digital-only orders

| Field | Value |
| --- | --- |
| **Task ID** | `VF-DIGITAL-SHIPPING-f1536549` |
| **Category** | edge_case_handling |
| **Difficulty** | medium |
| **Estimated scope** | ~40 changed lines across 3 files |
| **Relevant modules** | `shopcart/pricing.py`, `shopcart/models.py`, `shopcart/cart.py` |
| **Starting repository** | `shopcart` at commit `83119669a79ade4414f31d7874169d73b76b653e` |
| **Repository content hash** | `5b160a8bf5ab7a42b5e7dc01f598fcb2ff4f73558e8e2c853d7a4d124f5ca0ce` |

## Problem

`shipping_cents` in `shopcart/pricing.py` derives shipping from order value alone - its docstring states "shipping is derived from order value only". The catalog already distinguishes digital products (`Product.digital`), but `CartItem` in `shopcart/models.py` does not carry that flag, so the pricing engine cannot tell a downloadable e-book from a desk lamp. Customers buying only digital goods are charged 599 cents of shipping. Make shipping depend on the physical portion of the order.

## Business context

Digital sales are a third of order volume and generate the bulk of support contacts: customers are charged postage for a PDF download. Finance also has to reverse the shipping line manually because the warehouse never ships anything. Separately, the free-shipping threshold is being gamed - a cheap physical item attached to an expensive digital one currently escapes shipping if the combined value clears the threshold.

## Current behaviour

`shipping_cents(subtotal)` returns 0 for a non-positive subtotal, 0 at or above 7500 cents and 599 cents otherwise. `price_cart` passes the whole subtotal in. A cart holding only `SKU-EBOOK` (1800 cents, `digital=True`) is charged 599 cents of shipping, and a cart of one digital 7900-cent course plus a 1299-cent mug ships free because the combined 9199 clears the threshold.

## Required behaviour

Shipping is charged against the physical subtotal: the sum of line totals for items that are not digital. An order with no physical lines ships free, and the free-shipping threshold is assessed on the physical subtotal only. Physical-only orders price exactly as they do today and the public response shapes do not change.

## Functional requirements

- Carry the product's digital flag onto the cart line when an item is added.
- Default the flag to physical so existing construction sites and stored data keep working.
- Compute a physical subtotal from the cart's non-digital lines.
- Charge shipping on the physical subtotal; an order with a zero physical subtotal pays no shipping.
- Assess the 7500-cent free-shipping threshold against the physical subtotal, inclusive of the boundary.
- Keep tax on the full subtotal - digital goods are taxable.
- Keep `shipping_cents`' single-argument call contract working for existing callers.
- Do not add, rename or remove any key in the price breakdown.
- Do not add any key to the serialised cart line.

## Non-functional requirements

- No new dependencies.
- Money stays in integer cents.
- Physical-item pricing must be unchanged - this is a bug-shaped gap, not a repricing.

## Acceptance criteria

- A cart holding only `SKU-EBOOK` quotes `shipping_cents == 0`.
- For that cart, `total == subtotal + tax`.
- Two digital lines together still ship free.
- A digital e-book plus a 1299-cent mug is charged 599 cents.
- A 7900-cent digital course plus a 1299-cent mug has a subtotal above the threshold but is still charged 599 cents.
- A digital e-book plus a 12900-cent keyboard ships free.
- A physical subtotal of exactly 7500 cents ships free; 7499 pays 599.
- An empty cart quotes `shipping_cents == 0`.
- A 499-cent sticker pack still pays 599 cents of shipping.
- A digital-only checkout persists `shipping_cents == 0`.
- A physical-only cart of one mug still quotes exactly `{subtotal 1299, shipping 599, tax 110, total 2008}`.
- `shipping_cents(1000) == 599`, `shipping_cents(7500) == 0`, `shipping_cents(0) == 0`.
- `CartItem("SKU-X", 1, 100).digital is False`.
- A serialised cart line still has exactly the four pre-existing keys.
- The pre-existing test suite continues to pass unchanged.

## Constraints

- Confine changes to `shopcart/models.py`, `shopcart/pricing.py` and `shopcart/cart.py`.
- Do not change the tax rate, the flat rate or the threshold constants.
- Do not use product weight as the decision input - use the digital flag.
- Per-item shipping rates and carrier integration are out of scope.

## Technical assumptions

- `Product.digital` is authoritative for whether a line needs shipping.
- Mixed orders are shipped as a single parcel, so one flat rate applies.
- Tax treatment of digital goods is unchanged in this task.

## How your work will be tested

- Digital-only tests at both the HTTP and pricing-function level.
- Mixed-cart tests, including the threshold-gaming case where order value clears the threshold but the physical part does not.
- Boundary tests either side of the free-shipping threshold on the physical subtotal.
- A persistence test that a digital-only order stores zero shipping.
- Backward-compatibility tests for `shipping_cents`' single-argument form, `CartItem`'s default and the serialised cart-line shape.

---
Grounded in: `shopcart/pricing.py::shipping_cents`, `shopcart/pricing.py::price_cart`, `shopcart/models.py::CartItem`, `shopcart/cart.py::CartService.add_item`

_Prose source: deterministic-template (offline, no model call). A hidden acceptance suite will be executed against your
patch; it asserts observable behaviour only._
