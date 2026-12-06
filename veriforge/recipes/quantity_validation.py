"""Recipe: strict quantity validation on the cart-item endpoint."""

from __future__ import annotations

from typing import List, Optional

from ..models import GeneratedTests, PatchOp, RepoContext, TaskSpec
from .base import Binding, Recipe, TEST_HEADER, register

ADD_ITEM_OLD = '''    def add_item(self, cart_id: str, sku: str, quantity: int = 1) -> Cart:
        """Add `quantity` units of `sku` to the cart.

        Quantity is taken as supplied by the caller.
        """
        cart = self.get_cart(cart_id)
        product = self.catalog.get(sku)
        self.inventory.reserve(sku, quantity)
'''

ADD_ITEM_NEW = '''    MAX_QUANTITY_PER_LINE = 99

    @classmethod
    def _validate_quantity(cls, quantity) -> int:
        """Coerce-free validation of a caller-supplied quantity.

        Booleans are rejected explicitly: `bool` is a subclass of `int` in Python and
        `True` must not silently mean "one unit".
        """
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise ValidationError(
                "quantity must be an integer",
                field="quantity",
                reason="not_an_integer",
                received=repr(quantity),
            )
        if quantity < 1:
            raise ValidationError(
                "quantity must be at least 1",
                field="quantity",
                reason="below_minimum",
                received=quantity,
            )
        if quantity > cls.MAX_QUANTITY_PER_LINE:
            raise ValidationError(
                f"quantity must not exceed {cls.MAX_QUANTITY_PER_LINE} per line",
                field="quantity",
                reason="above_maximum",
                received=quantity,
                maximum=cls.MAX_QUANTITY_PER_LINE,
            )
        return quantity

    def add_item(self, cart_id: str, sku: str, quantity: int = 1) -> Cart:
        """Add `quantity` units of `sku` to the cart.

        The quantity is validated before any inventory is reserved, so a rejected
        request leaves no reservation behind.
        """
        cart = self.get_cart(cart_id)
        quantity = self._validate_quantity(quantity)
        product = self.catalog.get(sku)
        existing = cart.find(sku)
        current = existing.quantity if existing is not None else 0
        if current + quantity > self.MAX_QUANTITY_PER_LINE:
            raise ValidationError(
                f"cart line for {sku} would exceed {self.MAX_QUANTITY_PER_LINE} units",
                field="quantity",
                reason="line_total_above_maximum",
                current=current,
                requested=quantity,
                maximum=self.MAX_QUANTITY_PER_LINE,
            )
        self.inventory.reserve(sku, quantity)
'''

TESTS = '''import pytest

from shopcart.models import ValidationError


def _add(client, cart_id, sku="SKU-MUG", quantity=1):
    return client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": quantity})


def _inventory(client, sku="SKU-MUG"):
    return client.get("/api/inventory").get_json()[sku]


# --- invalid quantities are rejected with 422 -----------------------------------
@pytest.mark.parametrize("bad", [0, -1, -25])
def test_non_positive_quantity_rejected(client, cart_id, bad):
    resp = _add(client, cart_id, quantity=bad)
    assert resp.status_code == 422
    assert resp.get_json()["error"] == "validation_error"


@pytest.mark.parametrize("bad", ["2", 2.5, None, [2], {"n": 2}, True])
def test_non_integer_quantity_rejected(client, cart_id, bad):
    assert _add(client, cart_id, quantity=bad).status_code == 422


def test_quantity_above_line_maximum_rejected(client, cart_id):
    assert _add(client, cart_id, sku="SKU-STICKERS", quantity=100).status_code == 422


# --- boundaries -----------------------------------------------------------------
def test_quantity_of_one_is_accepted(client, cart_id):
    assert _add(client, cart_id, quantity=1).status_code == 200


def test_line_maximum_is_accepted(client, cart_id):
    resp = _add(client, cart_id, sku="SKU-STICKERS", quantity=99)
    assert resp.status_code == 200
    assert resp.get_json()["items"][0]["quantity"] == 99


def test_merged_quantity_beyond_maximum_rejected(client, cart_id):
    assert _add(client, cart_id, sku="SKU-STICKERS", quantity=60).status_code == 200
    assert _add(client, cart_id, sku="SKU-STICKERS", quantity=50).status_code == 422


def test_cart_unchanged_after_rejected_merge(client, cart_id):
    _add(client, cart_id, sku="SKU-STICKERS", quantity=60)
    _add(client, cart_id, sku="SKU-STICKERS", quantity=50)
    body = client.get(f"/api/carts/{cart_id}").get_json()
    assert [i["quantity"] for i in body["items"]] == [60]


# --- side effects: nothing is reserved for a rejected request -------------------
def test_rejected_quantity_reserves_no_inventory(client, cart_id):
    before = _inventory(client)["reserved"]
    _add(client, cart_id, quantity=0)
    assert _inventory(client)["reserved"] == before


def test_rejected_string_quantity_reserves_no_inventory(client, cart_id):
    before = _inventory(client)["available"]
    _add(client, cart_id, quantity="7")
    assert _inventory(client)["available"] == before


def test_rejected_request_leaves_cart_empty(client, cart_id):
    _add(client, cart_id, quantity=-4)
    assert client.get(f"/api/carts/{cart_id}").get_json()["items"] == []


# --- service layer --------------------------------------------------------------
def test_service_raises_validation_error(app):
    carts = app.extensions["shopcart"]["carts"]
    cart = carts.create_cart()
    with pytest.raises(ValidationError):
        carts.add_item(cart.cart_id, "SKU-MUG", 0)


def test_validation_precedes_sku_lookup(app):
    """An invalid quantity is reported as a validation error, not a 404 on the sku."""
    carts = app.extensions["shopcart"]["carts"]
    cart = carts.create_cart()
    with pytest.raises(ValidationError):
        carts.add_item(cart.cart_id, "SKU-DOES-NOT-EXIST", 0)


# --- regression: the valid path is untouched ------------------------------------
def test_default_quantity_is_one(client, cart_id):
    body = client.post(f"/api/carts/{cart_id}/items", json={"sku": "SKU-MUG"}).get_json()
    assert body["items"][0]["quantity"] == 1


def test_valid_merge_still_accumulates(client, cart_id):
    _add(client, cart_id, quantity=2)
    body = _add(client, cart_id, quantity=3).get_json()
    assert body["items"][0]["quantity"] == 5


def test_missing_sku_still_422(client, cart_id):
    assert client.post(f"/api/carts/{cart_id}/items", json={}).status_code == 422
'''


@register
class QuantityValidationRecipe(Recipe):
    recipe_id = "quantity_validation"
    category = "data_validation"
    difficulty = "easy"
    title = "Validate cart item quantities before reserving inventory"
    scope = "~55 added lines in 1 file"
    required_roles = {"cart": "cart.py"}
    required_anchors = {"cart": (ADD_ITEM_OLD,)}

    def bind(self, ctx: RepoContext) -> Optional[Binding]:
        cart = next((m.path for m in ctx.source_modules() if m.path.endswith("cart.py")), None)
        if not cart or not self.anchored(ctx, cart, ADD_ITEM_OLD):
            return None
        text = self.read(ctx, cart) or ""
        if "ValidationError" in text.split("\n\n")[0]:
            return None
        return Binding(
            key="cart.add_item",
            paths={"cart": cart},
            symbols={"add_item": "CartService.add_item"},
            facts={"max_per_line": 99},
        )

    def spec(self, ctx: RepoContext, b: Binding, task_id: str) -> TaskSpec:
        cart = b.paths["cart"]
        route = next((r.http_path for r in ctx.routes
                      if r.http_method == "POST" and r.http_path.endswith("/items")),
                     "/api/carts/<cart_id>/items")
        return TaskSpec(
            task_id=task_id,
            title=self.title,
            category=self.category,
            difficulty=self.difficulty,
            problem_statement=(
                f"`CartService.add_item` in `{cart}` forwards the caller's `quantity` straight "
                f"into `Inventory.reserve` without validating it. The only guard is "
                f"`Inventory.reserve`'s own positivity check, which runs *after* the cart has "
                f"been fetched and which produces an inventory-flavoured error for what is really "
                f"a bad request. Non-integer quantities are not rejected at all. Add strict "
                f"request validation for `POST {route}`."
            ),
            business_context=(
                "The storefront ships a quantity stepper, but partners also call the cart API "
                "directly and have sent quantities such as \"3\", 2.5, 0 and 5000. These create "
                "nonsense cart lines, stale inventory reservations that never expire, and "
                "warehouse pick lists that cannot be fulfilled. Validation has to happen at the "
                "cart boundary, before any inventory is touched."
            ),
            existing_behavior=(
                "`add_item(cart_id, sku, quantity=1)` loads the cart, looks up the product and "
                "immediately calls `inventory.reserve(sku, quantity)`. A quantity of 0 or less "
                "surfaces as an inventory validation error; a string or float quantity propagates "
                "into the reservation arithmetic; there is no upper bound; and a request rejected "
                "downstream can still leave a reservation in place."
            ),
            expected_behavior=(
                "Quantities are validated at the cart service boundary before the product lookup "
                "and before any reservation. Invalid quantities return HTTP 422 with the existing "
                "`validation_error` envelope and a machine-readable reason, and leave the cart and "
                "the inventory completely unchanged."
            ),
            functional_requirements=[
                "Reject any quantity that is not a Python `int`, including numeric strings, "
                "floats, `None`, lists and dicts.",
                "Reject `bool` quantities explicitly - `True` must not be accepted as 1.",
                "Reject quantities below 1.",
                f"Reject quantities above a documented per-line maximum of "
                f"{b.facts['max_per_line']}.",
                f"Reject a request whose merged line total would exceed "
                f"{b.facts['max_per_line']} units, and leave the existing line untouched.",
                "Validate before the catalog lookup and before `Inventory.reserve`, so a rejected "
                "request creates no reservation.",
                "Raise the existing `ValidationError` so the API layer returns HTTP 422 with "
                "`error == \"validation_error\"`.",
                "Include a machine-readable `reason` in the error details: `not_an_integer`, "
                "`below_minimum`, `above_maximum` or `line_total_above_maximum`.",
                "An omitted quantity continues to default to 1.",
            ],
            non_functional_requirements=[
                "No new dependencies and no request-schema framework.",
                "The per-line maximum must be a named constant, not a literal buried in a branch.",
            ],
            acceptance_criteria=[
                "`quantity` of 0, -1 or -25 returns 422 with `error == \"validation_error\"`.",
                "`quantity` of \"2\", 2.5, None, [2], {\"n\": 2} or True returns 422.",
                "`quantity` of 100 returns 422; 99 is accepted and stored as 99.",
                "Adding 60 then 50 of the same sku returns 422 and leaves the line at 60.",
                "A rejected request changes neither `reserved` nor `available` in "
                "`GET /api/inventory`.",
                "A rejected request leaves the cart's `items` empty.",
                "An invalid quantity combined with an unknown sku raises the validation error, "
                "not a not-found error.",
                "Omitting `quantity` still adds exactly one unit.",
                "Two valid additions of the same sku still accumulate.",
                "The pre-existing test suite continues to pass unchanged.",
            ],
            constraints=[
                f"Confine the change to `{cart}`.",
                "Do not weaken or move `Inventory.reserve`'s own positivity check.",
                "Do not coerce input types - reject them.",
                "Do not change the success response shape.",
            ],
            relevant_modules=[cart],
            grounded_symbols=[f"{cart}::CartService.add_item"],
            estimated_scope=self.scope,
            technical_assumptions=[
                "99 units per line is the agreed business maximum.",
                "Validation applies per request line, not to the cart as a whole.",
            ],
            test_expectations=[
                "Parameterised negative tests across non-positive and non-integer quantities.",
                "Boundary tests at 1, 99 and 100, plus the merged-line boundary.",
                "Side-effect tests proving no inventory reservation and no cart mutation occur "
                "on rejection.",
                "Ordering test proving validation precedes the sku lookup.",
                "Regression tests for the default quantity and valid accumulation.",
            ],
        )

    def patch(self, ctx: RepoContext, b: Binding) -> List[PatchOp]:
        cart = b.paths["cart"]
        return [
            PatchOp(
                op="replace_once", path=cart,
                old="from .models import Cart, CartItem, NotFoundError",
                new="from .models import Cart, CartItem, NotFoundError, ValidationError",
            ),
            PatchOp(op="replace_once", path=cart, old=ADD_ITEM_OLD, new=ADD_ITEM_NEW),
        ]

    def tests(self, ctx: RepoContext, b: Binding, task_id: str) -> GeneratedTests:
        src = TEST_HEADER.format(task_id=task_id, recipe=self.recipe_id, category=self.category) + TESTS
        names = [ln.split("(")[0][4:] for ln in src.splitlines() if ln.startswith("def test_")]
        return GeneratedTests(
            path="tests/test_vf_quantity_validation.py",
            source=src,
            test_names=names,
            scenario_kinds=["invalid_input", "boundary", "side_effects", "ordering",
                            "regression", "http_contract"],
        )
