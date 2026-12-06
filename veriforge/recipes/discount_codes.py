"""Recipe: discount-code support at pricing and checkout time."""

from __future__ import annotations

from typing import List, Optional

from ..models import GeneratedTests, PatchOp, RepoContext, TaskSpec
from .base import Binding, Recipe, TEST_HEADER, register

DISCOUNTS_MODULE = '''"""Discount code registry and resolution."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, Optional

from .models import ValidationError


@dataclass(frozen=True)
class DiscountRule:
    code: str
    kind: str                 # "percentage" | "fixed"
    value: int                # basis points for percentage, cents for fixed
    min_subtotal_cents: int = 0
    valid_until: Optional[str] = None   # ISO date, inclusive

    def expired(self, today: Optional[date] = None) -> bool:
        if not self.valid_until:
            return False
        return (today or date.today()) > date.fromisoformat(self.valid_until)


DISCOUNT_RULES: Dict[str, DiscountRule] = {
    "WELCOME10": DiscountRule("WELCOME10", "percentage", 1000, min_subtotal_cents=2000),
    "SAVE5": DiscountRule("SAVE5", "fixed", 500, min_subtotal_cents=1000),
    "TENOFF": DiscountRule("TENOFF", "fixed", 1000, min_subtotal_cents=0),
    "BLACKFRIDAY20": DiscountRule("BLACKFRIDAY20", "percentage", 2000, min_subtotal_cents=5000),
    "LEGACY2020": DiscountRule("LEGACY2020", "percentage", 1500, valid_until="2020-12-31"),
}


def normalize_code(code: str) -> str:
    return str(code).strip().upper()


def resolve_discount(code: str, subtotal_cents: int) -> DiscountRule:
    """Resolve a user-supplied code, or raise ValidationError with a machine reason."""
    if code is None or not str(code).strip():
        raise ValidationError("discount code must not be blank", reason="unknown_code")
    rule = DISCOUNT_RULES.get(normalize_code(code))
    if rule is None:
        raise ValidationError(
            f"unknown discount code {normalize_code(code)!r}", reason="unknown_code"
        )
    if rule.expired():
        raise ValidationError(
            f"discount code {rule.code} has expired", reason="expired", code=rule.code
        )
    if subtotal_cents < rule.min_subtotal_cents:
        raise ValidationError(
            f"discount code {rule.code} requires a subtotal of at least "
            f"{rule.min_subtotal_cents} cents",
            reason="minimum_subtotal_not_met",
            code=rule.code,
            min_subtotal_cents=rule.min_subtotal_cents,
        )
    return rule


def discount_amount_cents(rule: DiscountRule, subtotal_cents: int) -> int:
    """Discount for `rule`, rounded half-up and capped at the subtotal."""
    if subtotal_cents <= 0:
        return 0
    if rule.kind == "percentage":
        amount = (subtotal_cents * rule.value + 5000) // 10000
    else:
        amount = rule.value
    return max(0, min(amount, subtotal_cents))
'''

PRICE_CART_OLD = '''def price_cart(items: List[CartItem]) -> Dict[str, int]:
    """Produce the full price breakdown for a list of cart items."""
    subtotal = subtotal_cents(items)
    shipping = shipping_cents(subtotal)
    tax = tax_cents(subtotal)
    return {
        "subtotal_cents": subtotal,
        "shipping_cents": shipping,
        "tax_cents": tax,
        "total_cents": subtotal + shipping + tax,
    }
'''

PRICE_CART_NEW = '''def price_cart(items: List[CartItem], discount_code: Optional[str] = None) -> Dict[str, int]:
    """Produce the full price breakdown for a list of cart items.

    When `discount_code` is supplied it is resolved against the discount registry and
    deducted from the subtotal *before* shipping and tax are derived. Omitting the code
    leaves the breakdown byte-identical to the pre-discount behaviour.
    """
    subtotal = subtotal_cents(items)
    if discount_code is None:
        shipping = shipping_cents(subtotal)
        tax = tax_cents(subtotal)
        return {
            "subtotal_cents": subtotal,
            "shipping_cents": shipping,
            "tax_cents": tax,
            "total_cents": subtotal + shipping + tax,
        }

    rule = resolve_discount(discount_code, subtotal)
    discount = discount_amount_cents(rule, subtotal)
    discounted = subtotal - discount
    shipping = shipping_cents(discounted)
    tax = tax_cents(discounted)
    return {
        "subtotal_cents": subtotal,
        "discount_cents": discount,
        "discount_code": rule.code,
        "shipping_cents": shipping,
        "tax_cents": tax,
        "total_cents": discounted + shipping + tax,
    }
'''

QUOTE_OLD = '''    def quote(self, cart_id: str) -> Dict[str, int]:
        """Price breakdown for the cart without placing an order."""
        cart = self.get_cart(cart_id)
        return price_cart(cart.items)
'''

QUOTE_NEW = '''    def quote(self, cart_id: str, discount_code: Optional[str] = None) -> Dict[str, int]:
        """Price breakdown for the cart without placing an order."""
        cart = self.get_cart(cart_id)
        return price_cart(cart.items, discount_code=discount_code)
'''

PLACE_ORDER_OLD = '''    def place_order(self, cart_id: str) -> Order:
        """Price the cart, commit stock and persist an order.

        Every call creates a brand new order for the cart.
        """
        cart = self.cart_service.get_cart(cart_id)
        if not cart.items:
            raise ValidationError("cannot place an order for an empty cart", cart_id=cart_id)

        breakdown = price_cart(cart.items)
        order = Order(
            order_id=f"ord_{uuid.uuid4().hex[:12]}",
            cart_id=cart_id,
            lines=[item.to_dict() for item in cart.items],
            subtotal_cents=breakdown["subtotal_cents"],
            shipping_cents=breakdown["shipping_cents"],
            tax_cents=breakdown["tax_cents"],
            total_cents=breakdown["total_cents"],
        )
'''

PLACE_ORDER_NEW = '''    def place_order(self, cart_id: str, discount_code: Optional[str] = None) -> Order:
        """Price the cart, commit stock and persist an order.

        Every call creates a brand new order for the cart. A supplied `discount_code`
        is validated and recorded on the order.
        """
        cart = self.cart_service.get_cart(cart_id)
        if not cart.items:
            raise ValidationError("cannot place an order for an empty cart", cart_id=cart_id)

        breakdown = price_cart(cart.items, discount_code=discount_code)
        order = Order(
            order_id=f"ord_{uuid.uuid4().hex[:12]}",
            cart_id=cart_id,
            lines=[item.to_dict() for item in cart.items],
            subtotal_cents=breakdown["subtotal_cents"],
            shipping_cents=breakdown["shipping_cents"],
            tax_cents=breakdown["tax_cents"],
            total_cents=breakdown["total_cents"],
            discount_cents=breakdown.get("discount_cents", 0),
            discount_code=breakdown.get("discount_code"),
        )
'''

ORDER_OLD = '''@dataclass
class Order:
    order_id: str
    cart_id: str
    lines: List[Dict]
    subtotal_cents: int
    shipping_cents: int
    tax_cents: int
    total_cents: int
    status: str = "CONFIRMED"
'''

ORDER_NEW = '''@dataclass
class Order:
    order_id: str
    cart_id: str
    lines: List[Dict]
    subtotal_cents: int
    shipping_cents: int
    tax_cents: int
    total_cents: int
    status: str = "CONFIRMED"
    discount_cents: int = 0
    discount_code: Optional[str] = None
'''

TESTS = '''import pytest

from shopcart.models import CartItem, ValidationError
from shopcart.pricing import price_cart


def _items(*pairs):
    return [CartItem(sku, qty, price) for sku, qty, price in pairs]


def _add(client, cart_id, sku, qty=1):
    return client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": qty})


# --- functional: percentage and fixed discounts ---------------------------------
def test_percentage_discount_applied_to_subtotal():
    # 2 x 2499 = 4998; 10% rounded half-up = 500
    breakdown = price_cart(_items(("SKU-TSHIRT", 2, 2499)), discount_code="WELCOME10")
    assert breakdown["subtotal_cents"] == 4998
    assert breakdown["discount_cents"] == 500
    assert breakdown["discount_code"] == "WELCOME10"


def test_fixed_discount_applied_to_subtotal():
    breakdown = price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="SAVE5")
    assert breakdown["discount_cents"] == 500


def test_tax_is_charged_on_the_discounted_base():
    breakdown = price_cart(_items(("SKU-TSHIRT", 2, 2499)), discount_code="WELCOME10")
    # taxable base 4498 -> 8.5% half-up = 382
    assert breakdown["tax_cents"] == 382
    assert breakdown["total_cents"] == 4498 + breakdown["shipping_cents"] + 382


def test_total_equals_discounted_subtotal_plus_shipping_and_tax():
    breakdown = price_cart(_items(("SKU-HOODIE", 1, 5999)), discount_code="BLACKFRIDAY20")
    expected = (
        breakdown["subtotal_cents"]
        - breakdown["discount_cents"]
        + breakdown["shipping_cents"]
        + breakdown["tax_cents"]
    )
    assert breakdown["total_cents"] == expected


# --- boundary conditions --------------------------------------------------------
def test_free_shipping_threshold_uses_the_discounted_subtotal():
    # 7900 qualifies for free shipping, but after a 10% discount 7110 does not.
    plain = price_cart(_items(("SKU-COURSE", 1, 7900)))
    discounted = price_cart(_items(("SKU-COURSE", 1, 7900)), discount_code="WELCOME10")
    assert plain["shipping_cents"] == 0
    assert discounted["shipping_cents"] == 599


def test_discount_is_capped_at_the_subtotal():
    breakdown = price_cart(_items(("SKU-STICKERS", 1, 499)), discount_code="TENOFF")
    assert breakdown["discount_cents"] == 499
    assert breakdown["total_cents"] == 0


def test_minimum_subtotal_boundary_is_inclusive():
    breakdown = price_cart(_items(("SKU-X", 1, 2000)), discount_code="WELCOME10")
    assert breakdown["discount_cents"] == 200


def test_code_is_case_and_whitespace_insensitive():
    a = price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="  save5 ")
    b = price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="SAVE5")
    assert a == b


# --- invalid input --------------------------------------------------------------
def test_unknown_code_is_rejected():
    with pytest.raises(ValidationError) as exc:
        price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="NOPE123")
    assert exc.value.details.get("reason") == "unknown_code"


def test_expired_code_is_rejected():
    with pytest.raises(ValidationError) as exc:
        price_cart(_items(("SKU-HOODIE", 1, 5999)), discount_code="LEGACY2020")
    assert exc.value.details.get("reason") == "expired"


def test_code_below_minimum_subtotal_is_rejected():
    with pytest.raises(ValidationError) as exc:
        price_cart(_items(("SKU-STICKERS", 1, 499)), discount_code="WELCOME10")
    assert exc.value.details.get("reason") == "minimum_subtotal_not_met"


def test_blank_code_is_rejected():
    with pytest.raises(ValidationError):
        price_cart(_items(("SKU-MUG", 1, 1299)), discount_code="   ")


# --- regression: behaviour without a code is unchanged --------------------------
def test_breakdown_without_a_code_is_unchanged():
    assert price_cart(_items(("SKU-X", 1, 1000))) == {
        "subtotal_cents": 1000,
        "shipping_cents": 599,
        "tax_cents": 85,
        "total_cents": 1684,
    }


# --- HTTP surface ---------------------------------------------------------------
def test_quote_endpoint_accepts_a_discount_code(client, cart_id):
    _add(client, cart_id, "SKU-TSHIRT", 2)
    body = client.get(f"/api/carts/{cart_id}/quote?discount_code=WELCOME10").get_json()
    assert body["discount_cents"] == 500
    assert body["total_cents"] == 4498 + body["shipping_cents"] + body["tax_cents"]


def test_quote_endpoint_rejects_invalid_code_with_422(client, cart_id):
    _add(client, cart_id, "SKU-TSHIRT", 2)
    resp = client.get(f"/api/carts/{cart_id}/quote?discount_code=NOPE123")
    assert resp.status_code == 422
    assert resp.get_json()["details"]["reason"] == "unknown_code"


def test_checkout_records_the_discount_on_the_order(client, cart_id):
    _add(client, cart_id, "SKU-HOODIE", 1)
    resp = client.post(f"/api/carts/{cart_id}/checkout", json={"discount_code": "BLACKFRIDAY20"})
    assert resp.status_code == 201
    order = resp.get_json()
    assert order["discount_cents"] == 1200
    assert order["discount_code"] == "BLACKFRIDAY20"
    assert order["total_cents"] == 4799 + order["shipping_cents"] + order["tax_cents"]


def test_persisted_order_retains_the_discount(client, cart_id):
    _add(client, cart_id, "SKU-HOODIE", 1)
    order_id = client.post(
        f"/api/carts/{cart_id}/checkout", json={"discount_code": "SAVE5"}
    ).get_json()["order_id"]
    stored = client.get(f"/api/orders/{order_id}").get_json()
    assert stored["discount_cents"] == 500


def test_checkout_with_invalid_code_does_not_create_an_order(client, cart_id):
    _add(client, cart_id, "SKU-HOODIE", 1)
    resp = client.post(f"/api/carts/{cart_id}/checkout", json={"discount_code": "NOPE123"})
    assert resp.status_code == 422
    assert client.get("/api/orders").get_json()["orders"] == []


def test_quote_is_repeatable(client, cart_id):
    _add(client, cart_id, "SKU-TSHIRT", 2)
    first = client.get(f"/api/carts/{cart_id}/quote?discount_code=WELCOME10").get_json()
    second = client.get(f"/api/carts/{cart_id}/quote?discount_code=WELCOME10").get_json()
    assert first == second
'''


@register
class DiscountCodesRecipe(Recipe):
    recipe_id = "discount_codes"
    category = "feature_implementation"
    difficulty = "medium"
    title = "Support discount codes during pricing and checkout"
    scope = "~95 added lines across 6 files (1 new module)"
    required_roles = {"pricing": "pricing.py", "cart": "cart.py",
                       "checkout": "checkout.py", "models": "models.py",
                       "api": "api.py", "db": "db.py"}
    required_anchors = {"pricing": (PRICE_CART_OLD,), "cart": (QUOTE_OLD,),
                        "checkout": (PLACE_ORDER_OLD,), "models": (ORDER_OLD,)}

    def bind(self, ctx: RepoContext) -> Optional[Binding]:
        pricing = next((m.path for m in ctx.source_modules() if m.path.endswith("pricing.py")), None)
        cart = next((m.path for m in ctx.source_modules() if m.path.endswith("cart.py")), None)
        checkout = next((m.path for m in ctx.source_modules() if m.path.endswith("checkout.py")), None)
        models = next((m.path for m in ctx.source_modules() if m.path.endswith("models.py")), None)
        api = next((m.path for m in ctx.source_modules() if m.path.endswith("api.py")), None)
        db = next((m.path for m in ctx.source_modules() if m.path.endswith("db.py")), None)
        if not all([pricing, cart, checkout, models, api, db]):
            return None
        if not (self.anchored(ctx, pricing, PRICE_CART_OLD)
                and self.anchored(ctx, cart, QUOTE_OLD)
                and self.anchored(ctx, checkout, PLACE_ORDER_OLD)
                and self.anchored(ctx, models, ORDER_OLD)):
            return None
        pkg = pricing.rsplit("/", 1)[0]
        return Binding(
            key="pricing+checkout",
            paths={"pricing": pricing, "cart": cart, "checkout": checkout,
                   "models": models, "api": api,
                   "discounts": f"{pkg}/discounts.py",
                   "db": next((m.path for m in ctx.source_modules()
                               if m.path.endswith("db.py")), "")},
            symbols={"price_cart": "price_cart", "place_order": "CheckoutService.place_order",
                     "quote": "CartService.quote", "Order": "Order"},
            facts={"package": pkg.split("/")[-1],
                   "free_shipping_threshold": 7500, "tax_bps": 850},
        )

    def spec(self, ctx: RepoContext, b: Binding, task_id: str) -> TaskSpec:
        p = b.paths
        return TaskSpec(
            task_id=task_id,
            title=self.title,
            category=self.category,
            difficulty=self.difficulty,
            problem_statement=(
                f"`{p['pricing']}` prices a cart from its line items only: "
                f"`price_cart(items)` derives shipping and tax straight from the subtotal and "
                f"there is no way to express a promotional discount. Add first-class "
                f"discount-code support so that a code can be applied when a cart is quoted "
                f"(`GET /api/carts/<cart_id>/quote`) and when an order is placed "
                f"(`POST /api/carts/<cart_id>/checkout`), with the discount recorded on the "
                f"persisted order."
            ),
            business_context=(
                "Marketing runs seasonal promotions and welcome offers. Today those codes are "
                "honoured manually by support staff after the order is placed, which produces "
                "mismatched totals between the storefront, the order record and the payment "
                "capture. The pricing engine has to become the single source of truth for a "
                "discounted total."
            ),
            existing_behavior=(
                f"`price_cart(items)` returns `subtotal_cents`, `shipping_cents`, `tax_cents` "
                f"and `total_cents`. `CartService.quote` and `CheckoutService.place_order` take "
                f"no discount argument, and `Order` in `{p['models']}` has no discount field. "
                f"Shipping is waived at or above {b.facts['free_shipping_threshold']} cents of "
                f"subtotal and tax is {b.facts['tax_bps']} basis points of the subtotal."
            ),
            expected_behavior=(
                "A caller may supply a discount code. Valid codes reduce the subtotal; shipping "
                "and tax are then derived from the *discounted* amount. Invalid codes are "
                "rejected with HTTP 422 and a machine-readable reason, and no order is created. "
                "Callers that supply no code see exactly today's behaviour and response shape."
            ),
            functional_requirements=[
                "Introduce a discount registry exposing at least a percentage rule and a "
                "fixed-amount rule, each able to carry a minimum-subtotal threshold and an "
                "optional expiry date.",
                "Seed the registry with: WELCOME10 (10% off, minimum subtotal 2000 cents), "
                "SAVE5 (500 cents off, minimum 1000), TENOFF (1000 cents off, no minimum), "
                "BLACKFRIDAY20 (20% off, minimum 5000) and LEGACY2020 (expired on 2020-12-31).",
                "`price_cart(items, discount_code=None)` must accept an optional code and, when "
                "one is given, add `discount_cents` and the canonical `discount_code` to the "
                "returned breakdown.",
                "Percentage discounts round half-up to the nearest cent; the discount is capped "
                "at the subtotal so a total can never be negative.",
                "Shipping and tax must both be computed from `subtotal - discount`.",
                "Codes are matched case-insensitively after trimming surrounding whitespace.",
                "Reject a code with a `ValidationError` (HTTP 422) carrying "
                "`details.reason` of `unknown_code`, `expired` or `minimum_subtotal_not_met`.",
                f"`GET {self._quote_route(ctx)}` must accept a `discount_code` query parameter and "
                f"`POST {self._checkout_route(ctx)}` must accept `discount_code` in the JSON body.",
                "Persist `discount_cents` and `discount_code` with the order so a stored order can "
                "be re-read with its discount intact.",
            ],
            non_functional_requirements=[
                "No new third-party dependencies.",
                "Money stays in integer cents throughout; no floating point arithmetic.",
                "Follow the existing error model: domain failures raise a `ShopCartError` subclass "
                "that the API layer translates into a status code.",
            ],
            acceptance_criteria=[
                "A 4998-cent subtotal with WELCOME10 yields `discount_cents == 500`.",
                "Tax on that cart is 382 cents (8.5% of the discounted 4498), not 425.",
                "A 7900-cent cart ships free, but the same cart with WELCOME10 is charged "
                "599 cents of shipping because the discounted subtotal falls below the threshold.",
                "TENOFF on a 499-cent cart discounts only 499 cents and the total is 0.",
                "A subtotal of exactly 2000 cents satisfies WELCOME10's minimum.",
                "`'  save5 '` and `'SAVE5'` produce identical breakdowns.",
                "Unknown, expired and below-minimum codes raise a validation error whose "
                "`details.reason` is `unknown_code`, `expired` and `minimum_subtotal_not_met`.",
                "`price_cart(items)` with no code returns exactly the four pre-existing keys.",
                "A checkout with BLACKFRIDAY20 on a 5999-cent cart stores "
                "`discount_cents == 1200` and the discount survives a re-read of the order.",
                "A checkout with an invalid code returns 422 and creates no order.",
                "The pre-existing test suite continues to pass unchanged.",
            ],
            constraints=[
                f"Keep the change inside `{b.facts['package']}/`; do not restructure the package.",
                "Do not change the existing response keys or their meanings.",
                "Do not alter the tax rate or the free-shipping threshold constants.",
                "Only one code may be applied per cart - stacking is out of scope.",
            ],
            relevant_modules=[p["pricing"], p["cart"], p["checkout"], p["models"], p["api"]],
            grounded_symbols=[
                f"{p['pricing']}::price_cart",
                f"{p['cart']}::CartService.quote",
                f"{p['checkout']}::CheckoutService.place_order",
                f"{p['models']}::Order",
            ],
            estimated_scope=self.scope,
            technical_assumptions=[
                "Expiry is evaluated against the system date; LEGACY2020 is therefore always expired.",
                "The discount registry is static configuration - no persistence or admin API needed.",
                "Discounts apply to the whole cart, not to individual lines.",
            ],
            test_expectations=[
                "Unit tests over the pricing function for percentage, fixed, rounding, capping "
                "and threshold-ordering behaviour.",
                "Negative tests for unknown, expired, blank and below-minimum codes.",
                "HTTP tests for the quote and checkout endpoints, including the 422 path and the "
                "absence of a persisted order on failure.",
                "A regression assertion that the no-code breakdown is byte-identical to today's.",
            ],
        )

    def _quote_route(self, ctx: RepoContext) -> str:
        for r in ctx.routes:
            if r.http_method == "GET" and "quote" in (r.http_path or ""):
                return r.http_path
        return "/api/carts/<cart_id>/quote"

    def _checkout_route(self, ctx: RepoContext) -> str:
        for r in ctx.routes:
            if r.http_method == "POST" and "checkout" in (r.http_path or ""):
                return r.http_path
        return "/api/carts/<cart_id>/checkout"

    def patch(self, ctx: RepoContext, b: Binding) -> List[PatchOp]:
        p = b.paths
        return [
            PatchOp(op="create", path=p["discounts"], content=DISCOUNTS_MODULE),
            PatchOp(op="replace_once", path=p["models"], old=ORDER_OLD, new=ORDER_NEW),
            PatchOp(
                op="replace_once", path=p["pricing"],
                old="from typing import Dict, List\n\nfrom .models import CartItem\n",
                new="from typing import Dict, List, Optional\n\nfrom .discounts import "
                    "discount_amount_cents, resolve_discount\nfrom .models import CartItem\n",
            ),
            PatchOp(op="replace_once", path=p["pricing"], old=PRICE_CART_OLD, new=PRICE_CART_NEW),
            PatchOp(op="replace_once", path=p["cart"], old=QUOTE_OLD, new=QUOTE_NEW),
            PatchOp(op="replace_once", path=p["checkout"], old=PLACE_ORDER_OLD, new=PLACE_ORDER_NEW),
            PatchOp(
                op="replace_once", path=p["api"],
                old='''@api.get("/api/carts/<cart_id>/quote")
def quote(cart_id: str):
    return jsonify(services()["carts"].quote(cart_id))''',
                new='''@api.get("/api/carts/<cart_id>/quote")
def quote(cart_id: str):
    return jsonify(
        services()["carts"].quote(cart_id, discount_code=request.args.get("discount_code"))
    )''',
            ),
            PatchOp(
                op="replace_once", path=p["api"],
                old='''    """Place an order for the cart."""
    order = services()["checkout"].place_order(cart_id)''',
                new='''    """Place an order for the cart."""
    payload = request.get_json(silent=True) or {}
    order = services()["checkout"].place_order(
        cart_id, discount_code=payload.get("discount_code")
    )''',
            ),
            PatchOp(
                op="replace_once", path=p["db"],
                old="    total_cents    INTEGER NOT NULL,\n    status         TEXT NOT NULL DEFAULT 'CONFIRMED',",
                new="    total_cents    INTEGER NOT NULL,\n    discount_cents INTEGER NOT NULL DEFAULT 0,\n"
                    "    discount_code  TEXT,\n    status         TEXT NOT NULL DEFAULT 'CONFIRMED',",
            ),
            PatchOp(
                op="replace_once", path=p["db"],
                old='''            "INSERT INTO orders (order_id, cart_id, lines_json, subtotal_cents,"
            " shipping_cents, tax_cents, total_cents, status)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",''',
                new='''            "INSERT INTO orders (order_id, cart_id, lines_json, subtotal_cents,"
            " shipping_cents, tax_cents, total_cents, discount_cents, discount_code, status)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",''',
            ),
            PatchOp(
                op="replace_once", path=p["db"],
                old="                order.total_cents,\n                order.status,",
                new="                order.total_cents,\n                order.discount_cents,\n"
                    "                order.discount_code,\n                order.status,",
            ),
        ]

    def tests(self, ctx: RepoContext, b: Binding, task_id: str) -> GeneratedTests:
        src = TEST_HEADER.format(task_id=task_id, recipe=self.recipe_id, category=self.category) + TESTS
        names = [ln.split("(")[0][4:] for ln in src.splitlines() if ln.startswith("def test_")]
        return GeneratedTests(
            path="tests/test_vf_discount_codes.py",
            source=src,
            test_names=names,
            scenario_kinds=["happy_path", "boundary", "invalid_input", "regression",
                            "http_contract", "persistence", "determinism"],
        )
