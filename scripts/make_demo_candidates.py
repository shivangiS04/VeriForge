#!/usr/bin/env python3
"""Build deliberately imperfect candidate solutions for the evaluation-runner demo.

These stand in for a coding agent's output: each is a *plausible* attempt that misses a
specific edge case. They exist to show that the generated hidden suites discriminate a
partial solution from a correct one. Diffs are rendered from the real baseline, so they
apply cleanly with `git apply`.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from veriforge.models import PatchOp                      # noqa: E402
from veriforge.patching import dry_run, render_diff       # noqa: E402

REPO = str(ROOT / "fixtures" / "shopcart")
OUT = ROOT / "demo" / "candidates"

# ---------------------------------------------------------------------------
# Candidate A: digital shipping, but the free-shipping threshold is still
# assessed against the whole order value instead of the physical portion.
# ---------------------------------------------------------------------------
DIGITAL_NAIVE = [
    PatchOp(
        op="replace_once", path="shopcart/models.py",
        old="""class CartItem:
    sku: str
    quantity: int
    unit_price_cents: int
""",
        new="""class CartItem:
    sku: str
    quantity: int
    unit_price_cents: int
    digital: bool = False
""",
    ),
    PatchOp(
        op="replace_once", path="shopcart/cart.py",
        old="""                CartItem(sku=sku, quantity=quantity, unit_price_cents=product.unit_price_cents)""",
        new="""                CartItem(
                    sku=sku,
                    quantity=quantity,
                    unit_price_cents=product.unit_price_cents,
                    digital=product.digital,
                )""",
    ),
    PatchOp(
        op="replace_once", path="shopcart/pricing.py",
        old="""    subtotal = subtotal_cents(items)
    shipping = shipping_cents(subtotal)""",
        new="""    subtotal = subtotal_cents(items)
    # Naive attempt: waive shipping only when every line is digital, but keep deriving
    # the free-shipping threshold from the full order value.
    if items and all(item.digital for item in items):
        shipping = 0
    else:
        shipping = shipping_cents(subtotal)""",
    ),
]

# ---------------------------------------------------------------------------
# Candidate B: quantity validation that only checks positivity, and does it
# after the inventory reservation has already been taken.
# ---------------------------------------------------------------------------
QUANTITY_NAIVE = [
    PatchOp(
        op="replace_once", path="shopcart/cart.py",
        old="""from .models import Cart, CartItem, NotFoundError""",
        new="""from .models import Cart, CartItem, NotFoundError, ValidationError""",
    ),
    PatchOp(
        op="replace_once", path="shopcart/cart.py",
        old="""        cart = self.get_cart(cart_id)
        product = self.catalog.get(sku)
        self.inventory.reserve(sku, quantity)""",
        new="""        cart = self.get_cart(cart_id)
        product = self.catalog.get(sku)
        self.inventory.reserve(sku, quantity)
        # Naive attempt: positivity only, checked after the reservation was taken.
        if quantity <= 0:
            raise ValidationError("quantity must be positive", field="quantity")""",
    ),
]

CANDIDATES = {
    "digital_shipping_naive.diff": DIGITAL_NAIVE,
    "quantity_validation_naive.diff": QUANTITY_NAIVE,
}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, ops in CANDIDATES.items():
        problems = dry_run(REPO, ops)
        if problems:
            print(f"FAILED to build {name}: {problems}")
            return 1
        (OUT / name).write_text(render_diff(REPO, ops))
        print(f"wrote demo/candidates/{name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
