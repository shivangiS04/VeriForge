"""Recipe: shipping must not be charged on digital-only orders."""

from __future__ import annotations

from typing import List, Optional

from ..models import GeneratedTests, PatchOp, RepoContext, TaskSpec
from .base import Binding, Recipe, TEST_HEADER, register

CARTITEM_OLD = '''@dataclass
class CartItem:
    sku: str
    quantity: int
    unit_price_cents: int

    @property
    def line_total_cents(self) -> int:
        return self.quantity * self.unit_price_cents
'''

CARTITEM_NEW = '''@dataclass
class CartItem:
    sku: str
    quantity: int
    unit_price_cents: int
    digital: bool = False

    @property
    def line_total_cents(self) -> int:
        return self.quantity * self.unit_price_cents
'''

SHIPPING_OLD = '''def shipping_cents(subtotal: int) -> int:
    """Flat-rate shipping, waived above the free-shipping threshold.

    Shipping is derived from order value only.
    """
    if subtotal <= 0:
        return 0
    if subtotal >= FREE_SHIPPING_THRESHOLD_CENTS:
        return 0
    return FLAT_SHIPPING_CENTS
'''

SHIPPING_NEW = '''def physical_subtotal_cents(items: List[CartItem]) -> int:
    """Sum of line totals for items that have to be physically shipped."""
    return sum(item.line_total_cents for item in items if not item.digital)


def shipping_cents(subtotal: int, physical_subtotal: Optional[int] = None) -> int:
    """Flat-rate shipping, waived above the free-shipping threshold.

    Shipping is charged against the *physical* portion of the order: an order with
    nothing to ship costs nothing to ship, and the free-shipping threshold is assessed
    on the physical subtotal rather than the order value. When `physical_subtotal` is
    omitted the whole subtotal is treated as physical, preserving the historic contract.
    """
    basis = subtotal if physical_subtotal is None else physical_subtotal
    if basis <= 0:
        return 0
    if basis >= FREE_SHIPPING_THRESHOLD_CENTS:
        return 0
    return FLAT_SHIPPING_CENTS
'''

PRICE_OLD = '''    subtotal = subtotal_cents(items)
    shipping = shipping_cents(subtotal)
    tax = tax_cents(subtotal)
'''

PRICE_NEW = '''    subtotal = subtotal_cents(items)
    shipping = shipping_cents(subtotal, physical_subtotal=physical_subtotal_cents(items))
    tax = tax_cents(subtotal)
'''

CART_OLD = '''            cart.items.append(
                CartItem(sku=sku, quantity=quantity, unit_price_cents=product.unit_price_cents)
            )
'''

CART_NEW = '''            cart.items.append(
                CartItem(
                    sku=sku,
                    quantity=quantity,
                    unit_price_cents=product.unit_price_cents,
                    digital=product.digital,
                )
            )
'''

TESTS = '''from shopcart.models import CartItem
from shopcart.pricing import FREE_SHIPPING_THRESHOLD_CENTS, price_cart, shipping_cents


def _add(client, cart_id, sku, qty=1):
    return client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": qty})


def _quote(client, cart_id):
    return client.get(f"/api/carts/{cart_id}/quote").get_json()


# --- digital-only orders ship free ----------------------------------------------
def test_digital_only_cart_pays_no_shipping(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 1)
    assert _quote(client, cart_id)["shipping_cents"] == 0


def test_digital_only_total_excludes_shipping(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 1)
    body = _quote(client, cart_id)
    assert body["total_cents"] == body["subtotal_cents"] + body["tax_cents"]


def test_several_digital_lines_still_ship_free(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 2)
    _add(client, cart_id, "SKU-COURSE", 1)
    assert _quote(client, cart_id)["shipping_cents"] == 0


def test_digital_only_unit_level():
    items = [CartItem("SKU-EBOOK", 1, 1800, digital=True)]
    assert price_cart(items)["shipping_cents"] == 0


# --- mixed carts are charged on the physical portion ----------------------------
def test_mixed_cart_pays_shipping_for_the_physical_part(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 1)
    _add(client, cart_id, "SKU-MUG", 1)
    assert _quote(client, cart_id)["shipping_cents"] == 599


def test_threshold_is_assessed_on_the_physical_subtotal(client, cart_id):
    """Order value clears the free-shipping threshold, the physical part does not."""
    _add(client, cart_id, "SKU-COURSE", 1)   # 7900, digital
    _add(client, cart_id, "SKU-MUG", 1)      # 1299, physical
    body = _quote(client, cart_id)
    assert body["subtotal_cents"] >= FREE_SHIPPING_THRESHOLD_CENTS
    assert body["shipping_cents"] == 599


def test_mixed_cart_with_a_large_physical_part_ships_free(client, cart_id):
    _add(client, cart_id, "SKU-EBOOK", 1)
    _add(client, cart_id, "SKU-KEYBOARD", 1)  # 12900, physical
    assert _quote(client, cart_id)["shipping_cents"] == 0


# --- boundaries -----------------------------------------------------------------
def test_physical_subtotal_exactly_at_the_threshold_ships_free():
    items = [
        CartItem("SKU-EBOOK", 1, 1800, digital=True),
        CartItem("SKU-PHYS", 1, FREE_SHIPPING_THRESHOLD_CENTS),
    ]
    assert price_cart(items)["shipping_cents"] == 0


def test_physical_subtotal_one_cent_below_the_threshold_pays_shipping():
    items = [
        CartItem("SKU-EBOOK", 1, 1800, digital=True),
        CartItem("SKU-PHYS", 1, FREE_SHIPPING_THRESHOLD_CENTS - 1),
    ]
    assert price_cart(items)["shipping_cents"] == 599


def test_empty_cart_pays_no_shipping(client, cart_id):
    assert _quote(client, cart_id)["shipping_cents"] == 0


def test_cheap_physical_item_still_pays_shipping(client, cart_id):
    _add(client, cart_id, "SKU-STICKERS", 1)
    assert _quote(client, cart_id)["shipping_cents"] == 599


# --- checkout and persistence ---------------------------------------------------
def test_digital_only_order_is_persisted_without_shipping(client, cart_id):
    _add(client, cart_id, "SKU-COURSE", 1)
    order = client.post(f"/api/carts/{cart_id}/checkout").get_json()
    assert order["shipping_cents"] == 0
    assert order["total_cents"] == order["subtotal_cents"] + order["tax_cents"]


# --- regression: physical-only pricing and response shape are unchanged ---------
def test_physical_only_cart_is_unchanged(client, cart_id):
    _add(client, cart_id, "SKU-MUG", 1)
    assert _quote(client, cart_id) == {
        "subtotal_cents": 1299,
        "shipping_cents": 599,
        "tax_cents": 110,
        "total_cents": 2008,
    }


def test_shipping_cents_single_argument_contract_is_preserved():
    assert shipping_cents(1000) == 599
    assert shipping_cents(FREE_SHIPPING_THRESHOLD_CENTS) == 0
    assert shipping_cents(0) == 0


def test_cart_item_defaults_to_physical():
    assert CartItem("SKU-X", 1, 100).digital is False


def test_cart_line_response_shape_is_unchanged(client, cart_id):
    body = _add(client, cart_id, "SKU-MUG", 1).get_json()
    assert set(body["items"][0]) == {"sku", "quantity", "unit_price_cents", "line_total_cents"}
'''


@register
class DigitalShippingRecipe(Recipe):
    recipe_id = "digital_shipping"
    category = "edge_case_handling"
    difficulty = "medium"
    title = "Stop charging shipping on digital-only orders"
    scope = "~40 changed lines across 3 files"
    required_roles = {"models": "models.py", "pricing": "pricing.py",
                       "cart": "cart.py"}
    required_anchors = {"models": (CARTITEM_OLD,),
                        "pricing": (SHIPPING_OLD, PRICE_OLD), "cart": (CART_OLD,)}

    def bind(self, ctx: RepoContext) -> Optional[Binding]:
        paths = {}
        for key, suffix in (("models", "models.py"), ("pricing", "pricing.py"),
                            ("cart", "cart.py")):
            found = next((m.path for m in ctx.source_modules() if m.path.endswith(suffix)), None)
            if not found:
                return None
            paths[key] = found
        if not (self.anchored(ctx, paths["models"], CARTITEM_OLD)
                and self.anchored(ctx, paths["pricing"], SHIPPING_OLD, PRICE_OLD)
                and self.anchored(ctx, paths["cart"], CART_OLD)):
            return None
        catalog = self.read(ctx, next((m.path for m in ctx.source_modules()
                                       if m.path.endswith("catalog.py")), "")) or ""
        if "digital" not in catalog:
            return None
        return Binding(
            key="pricing.shipping",
            paths=paths,
            symbols={"shipping_cents": "shipping_cents", "CartItem": "CartItem",
                     "add_item": "CartService.add_item"},
            facts={"threshold": 7500, "flat_rate": 599},
        )

    def spec(self, ctx: RepoContext, b: Binding, task_id: str) -> TaskSpec:
        p = b.paths
        return TaskSpec(
            task_id=task_id,
            title=self.title,
            category=self.category,
            difficulty=self.difficulty,
            problem_statement=(
                f"`shipping_cents` in `{p['pricing']}` derives shipping from order value alone - "
                f"its docstring states \"shipping is derived from order value only\". The catalog "
                f"already distinguishes digital products (`Product.digital`), but `CartItem` in "
                f"`{p['models']}` does not carry that flag, so the pricing engine cannot tell a "
                f"downloadable e-book from a desk lamp. Customers buying only digital goods are "
                f"charged {b.facts['flat_rate']} cents of shipping. Make shipping depend on the "
                f"physical portion of the order."
            ),
            business_context=(
                "Digital sales are a third of order volume and generate the bulk of support "
                "contacts: customers are charged postage for a PDF download. Finance also has to "
                "reverse the shipping line manually because the warehouse never ships anything. "
                "Separately, the free-shipping threshold is being gamed - a cheap physical item "
                "attached to an expensive digital one currently escapes shipping if the combined "
                "value clears the threshold."
            ),
            existing_behavior=(
                f"`shipping_cents(subtotal)` returns 0 for a non-positive subtotal, 0 at or above "
                f"{b.facts['threshold']} cents and {b.facts['flat_rate']} cents otherwise. "
                f"`price_cart` passes the whole subtotal in. A cart holding only `SKU-EBOOK` "
                f"(1800 cents, `digital=True`) is charged {b.facts['flat_rate']} cents of "
                f"shipping, and a cart of one digital 7900-cent course plus a 1299-cent mug ships "
                f"free because the combined 9199 clears the threshold."
            ),
            expected_behavior=(
                "Shipping is charged against the physical subtotal: the sum of line totals for "
                "items that are not digital. An order with no physical lines ships free, and the "
                "free-shipping threshold is assessed on the physical subtotal only. Physical-only "
                "orders price exactly as they do today and the public response shapes do not "
                "change."
            ),
            functional_requirements=[
                "Carry the product's digital flag onto the cart line when an item is added.",
                "Default the flag to physical so existing construction sites and stored data keep "
                "working.",
                "Compute a physical subtotal from the cart's non-digital lines.",
                "Charge shipping on the physical subtotal; an order with a zero physical subtotal "
                "pays no shipping.",
                f"Assess the {b.facts['threshold']}-cent free-shipping threshold against the "
                f"physical subtotal, inclusive of the boundary.",
                "Keep tax on the full subtotal - digital goods are taxable.",
                "Keep `shipping_cents`' single-argument call contract working for existing callers.",
                "Do not add, rename or remove any key in the price breakdown.",
                "Do not add any key to the serialised cart line.",
            ],
            non_functional_requirements=[
                "No new dependencies.",
                "Money stays in integer cents.",
                "Physical-item pricing must be unchanged - this is a bug-shaped gap, not a repricing.",
            ],
            acceptance_criteria=[
                "A cart holding only `SKU-EBOOK` quotes `shipping_cents == 0`.",
                "For that cart, `total == subtotal + tax`.",
                "Two digital lines together still ship free.",
                "A digital e-book plus a 1299-cent mug is charged 599 cents.",
                "A 7900-cent digital course plus a 1299-cent mug has a subtotal above the "
                "threshold but is still charged 599 cents.",
                "A digital e-book plus a 12900-cent keyboard ships free.",
                "A physical subtotal of exactly 7500 cents ships free; 7499 pays 599.",
                "An empty cart quotes `shipping_cents == 0`.",
                "A 499-cent sticker pack still pays 599 cents of shipping.",
                "A digital-only checkout persists `shipping_cents == 0`.",
                "A physical-only cart of one mug still quotes exactly "
                "`{subtotal 1299, shipping 599, tax 110, total 2008}`.",
                "`shipping_cents(1000) == 599`, `shipping_cents(7500) == 0`, "
                "`shipping_cents(0) == 0`.",
                "`CartItem(\"SKU-X\", 1, 100).digital is False`.",
                "A serialised cart line still has exactly the four pre-existing keys.",
                "The pre-existing test suite continues to pass unchanged.",
            ],
            constraints=[
                f"Confine changes to `{p['models']}`, `{p['pricing']}` and `{p['cart']}`.",
                "Do not change the tax rate, the flat rate or the threshold constants.",
                "Do not use product weight as the decision input - use the digital flag.",
                "Per-item shipping rates and carrier integration are out of scope.",
            ],
            relevant_modules=[p["pricing"], p["models"], p["cart"]],
            grounded_symbols=[
                f"{p['pricing']}::shipping_cents",
                f"{p['pricing']}::price_cart",
                f"{p['models']}::CartItem",
                f"{p['cart']}::CartService.add_item",
            ],
            estimated_scope=self.scope,
            technical_assumptions=[
                "`Product.digital` is authoritative for whether a line needs shipping.",
                "Mixed orders are shipped as a single parcel, so one flat rate applies.",
                "Tax treatment of digital goods is unchanged in this task.",
            ],
            test_expectations=[
                "Digital-only tests at both the HTTP and pricing-function level.",
                "Mixed-cart tests, including the threshold-gaming case where order value clears "
                "the threshold but the physical part does not.",
                "Boundary tests either side of the free-shipping threshold on the physical subtotal.",
                "A persistence test that a digital-only order stores zero shipping.",
                "Backward-compatibility tests for `shipping_cents`' single-argument form, "
                "`CartItem`'s default and the serialised cart-line shape.",
            ],
        )

    def patch(self, ctx: RepoContext, b: Binding) -> List[PatchOp]:
        p = b.paths
        return [
            PatchOp(op="replace_once", path=p["models"], old=CARTITEM_OLD, new=CARTITEM_NEW),
            PatchOp(op="replace_once", path=p["pricing"],
                    old="from typing import Dict, List\n",
                    new="from typing import Dict, List, Optional\n"),
            PatchOp(op="replace_once", path=p["pricing"], old=SHIPPING_OLD, new=SHIPPING_NEW),
            PatchOp(op="replace_once", path=p["pricing"], old=PRICE_OLD, new=PRICE_NEW),
            PatchOp(op="replace_once", path=p["cart"], old=CART_OLD, new=CART_NEW),
        ]

    def tests(self, ctx: RepoContext, b: Binding, task_id: str) -> GeneratedTests:
        src = TEST_HEADER.format(task_id=task_id, recipe=self.recipe_id, category=self.category) + TESTS
        names = [ln.split("(")[0][4:] for ln in src.splitlines() if ln.startswith("def test_")]
        return GeneratedTests(
            path="tests/test_vf_digital_shipping.py",
            source=src,
            test_names=names,
            scenario_kinds=["edge_case", "boundary", "mixed_input", "persistence",
                            "backward_compatibility", "regression"],
        )
