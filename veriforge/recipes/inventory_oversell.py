"""Recipe: fix the oversell defect in inventory reservation."""

from __future__ import annotations

from typing import List, Optional

from ..models import GeneratedTests, PatchOp, RepoContext, TaskSpec
from .base import Binding, Recipe, TEST_HEADER, register

RESERVE_OLD = '''    def reserve(self, sku: str, quantity: int) -> None:
        """Reserve `quantity` units of `sku`.

        The check compares the requested quantity against on-hand stock.
        """
        if quantity <= 0:
            raise ValidationError("reservation quantity must be positive", sku=sku)
        if quantity > self.on_hand(sku):
            raise OutOfStockError(
                f"only {self.on_hand(sku)} units of {sku} on hand",
                sku=sku,
                requested=quantity,
                on_hand=self.on_hand(sku),
            )
        self._reserved[sku] = self.reserved(sku) + quantity
'''

RESERVE_NEW = '''    def reserve(self, sku: str, quantity: int) -> None:
        """Reserve `quantity` units of `sku`.

        The check compares the requested quantity against *available* stock, i.e.
        on-hand minus units already reserved by other in-flight carts, so concurrent
        reservations can never oversell the same units.
        """
        if quantity <= 0:
            raise ValidationError("reservation quantity must be positive", sku=sku)
        available = self.available(sku)
        if quantity > available:
            raise OutOfStockError(
                f"only {available} units of {sku} available",
                sku=sku,
                requested=quantity,
                on_hand=self.on_hand(sku),
                reserved=self.reserved(sku),
                available=available,
            )
        self._reserved[sku] = self.reserved(sku) + quantity
'''

TESTS = '''import pytest

from shopcart.inventory import Inventory
from shopcart.models import OutOfStockError


# --- the defect, at the unit level ----------------------------------------------
def test_second_reservation_cannot_exceed_remaining_stock():
    inv = Inventory({"X": 5})
    inv.reserve("X", 3)
    with pytest.raises(OutOfStockError):
        inv.reserve("X", 3)


def test_available_never_goes_negative():
    inv = Inventory({"X": 5})
    inv.reserve("X", 3)
    with pytest.raises(OutOfStockError):
        inv.reserve("X", 3)
    assert inv.available("X") == 2
    assert inv.available("X") >= 0


def test_repeated_small_reservations_stop_at_stock():
    inv = Inventory({"X": 3})
    for _ in range(3):
        inv.reserve("X", 1)
    with pytest.raises(OutOfStockError):
        inv.reserve("X", 1)
    assert inv.reserved("X") == 3


def test_reserved_total_never_exceeds_on_hand():
    inv = Inventory({"X": 4})
    inv.reserve("X", 2)
    with pytest.raises(OutOfStockError):
        inv.reserve("X", 3)
    assert inv.reserved("X") <= inv.on_hand("X")


# --- boundaries -----------------------------------------------------------------
def test_reserving_exactly_the_remaining_units_succeeds():
    inv = Inventory({"X": 5})
    inv.reserve("X", 3)
    inv.reserve("X", 2)
    assert inv.available("X") == 0


def test_releasing_frees_the_units_again():
    inv = Inventory({"X": 5})
    inv.reserve("X", 5)
    inv.release("X", 2)
    inv.reserve("X", 2)
    assert inv.available("X") == 0


def test_committing_then_reserving_respects_new_on_hand():
    inv = Inventory({"X": 5})
    inv.reserve("X", 2)
    inv.commit("X", 2)
    with pytest.raises(OutOfStockError):
        inv.reserve("X", 4)
    inv.reserve("X", 3)
    assert inv.available("X") == 0


def test_unknown_sku_has_no_stock_to_reserve():
    with pytest.raises(OutOfStockError):
        Inventory({"X": 5}).reserve("MISSING", 1)


# --- error payload --------------------------------------------------------------
def test_out_of_stock_error_reports_available_units():
    inv = Inventory({"X": 5})
    inv.reserve("X", 4)
    with pytest.raises(OutOfStockError) as exc:
        inv.reserve("X", 2)
    assert exc.value.details["available"] == 1
    assert exc.value.details["requested"] == 2


# --- the defect, through the API ------------------------------------------------
def test_two_carts_cannot_oversell_the_same_units(client):
    first = client.post("/api/carts").get_json()["cart_id"]
    second = client.post("/api/carts").get_json()["cart_id"]
    # SKU-LAMP is seeded with 3 units on hand.
    assert client.post(f"/api/carts/{first}/items", json={"sku": "SKU-LAMP", "quantity": 2}).status_code == 200
    resp = client.post(f"/api/carts/{second}/items", json={"sku": "SKU-LAMP", "quantity": 2})
    assert resp.status_code == 409
    assert resp.get_json()["error"] == "out_of_stock"


def test_inventory_endpoint_never_reports_negative_availability(client):
    carts = [client.post("/api/carts").get_json()["cart_id"] for _ in range(4)]
    for cart in carts:
        client.post(f"/api/carts/{cart}/items", json={"sku": "SKU-LAMP", "quantity": 1})
    snapshot = client.get("/api/inventory").get_json()
    assert snapshot["SKU-LAMP"]["available"] >= 0
    assert snapshot["SKU-LAMP"]["reserved"] <= snapshot["SKU-LAMP"]["on_hand"]


def test_oversold_checkout_cannot_drive_stock_negative(client):
    first = client.post("/api/carts").get_json()["cart_id"]
    second = client.post("/api/carts").get_json()["cart_id"]
    client.post(f"/api/carts/{first}/items", json={"sku": "SKU-LAMP", "quantity": 3})
    client.post(f"/api/carts/{second}/items", json={"sku": "SKU-LAMP", "quantity": 3})
    client.post(f"/api/carts/{first}/checkout")
    client.post(f"/api/carts/{second}/checkout")
    assert client.get("/api/inventory").get_json()["SKU-LAMP"]["on_hand"] >= 0


# --- regression: the ordinary path is unaffected --------------------------------
def test_single_reservation_within_stock_still_works():
    inv = Inventory({"X": 10})
    inv.reserve("X", 4)
    assert inv.available("X") == 6


def test_release_is_still_floored_at_zero():
    inv = Inventory({"X": 5})
    inv.reserve("X", 1)
    inv.release("X", 4)
    assert inv.reserved("X") == 0
'''


@register
class InventoryOversellRecipe(Recipe):
    recipe_id = "inventory_oversell"
    category = "bug_fix"
    difficulty = "medium"
    title = "Fix oversell: reservations ignore units already reserved"
    scope = "~12 changed lines in 1 file"
    required_roles = {"inventory": "inventory.py"}
    required_anchors = {"inventory": (RESERVE_OLD,)}

    def bind(self, ctx: RepoContext) -> Optional[Binding]:
        inv = next((m.path for m in ctx.source_modules() if m.path.endswith("inventory.py")), None)
        if not inv or not self.anchored(ctx, inv, RESERVE_OLD):
            return None
        return Binding(
            key="inventory.reserve",
            paths={"inventory": inv},
            symbols={"reserve": "Inventory.reserve", "available": "Inventory.available"},
            facts={"defect": "reserve() compares against on_hand() instead of available()"},
        )

    def spec(self, ctx: RepoContext, b: Binding, task_id: str) -> TaskSpec:
        inv = b.paths["inventory"]
        return TaskSpec(
            task_id=task_id,
            title=self.title,
            category=self.category,
            difficulty=self.difficulty,
            problem_statement=(
                f"`Inventory.reserve` in `{inv}` guards against overselling by comparing the "
                f"requested quantity against `on_hand(sku)`. `on_hand` is the physical stock "
                f"count and takes no account of units already reserved by other in-flight carts. "
                f"Two carts can therefore each reserve the same units: the reserved total grows "
                f"past the on-hand count, `available()` turns negative, and both carts can check "
                f"out and drive physical stock below zero. Diagnose and fix the defect, and add "
                f"the regression coverage that should have caught it."
            ),
            business_context=(
                "Warehouse operations reported three oversold SKUs during a flash sale: the "
                "storefront accepted more units than existed, orders were confirmed, and the "
                "fulfilment team had to cancel and refund customers by hand. The reservation "
                "model exists precisely to prevent this, so the invariant \"reserved never "
                "exceeds on-hand\" has to hold."
            ),
            existing_behavior=(
                "`reserve(sku, quantity)` raises `OutOfStockError` only when "
                "`quantity > on_hand(sku)`. With 5 units on hand, reserving 3 twice succeeds: "
                "`reserved` becomes 6, `available()` returns -1, and `POST /api/carts/.../items` "
                "returns 200 for both carts. Committing both reservations leaves `on_hand` at -1."
            ),
            expected_behavior=(
                "A reservation succeeds only when the requested quantity is less than or equal to "
                "`available(sku)` (on-hand minus already reserved). Otherwise `OutOfStockError` is "
                "raised - surfacing as HTTP 409 - and its details report the units actually "
                "available. `available()` and `reserved()` must respect their invariants at all "
                "times: `0 <= reserved <= on_hand` and `available >= 0`."
            ),
            functional_requirements=[
                "Compare the requested quantity against available stock, not on-hand stock.",
                "Preserve the existing positivity check and its `ValidationError`.",
                "Keep raising `OutOfStockError` so the API layer still answers 409.",
                "Include `available` (and keep `requested`) in the error details so clients can "
                "show how many units remain.",
                "Reserving exactly the remaining units must still succeed.",
                "Released units must become reservable again.",
                "After `commit`, subsequent reservations must respect the reduced on-hand count.",
            ],
            non_functional_requirements=[
                "The fix must not change the public signatures of `reserve`, `release` or `commit`.",
                "No locking primitives or new dependencies - this is a logic defect, not a "
                "threading one.",
            ],
            acceptance_criteria=[
                "With 5 units on hand, reserving 3 then 3 raises `OutOfStockError`.",
                "After that failed attempt `available()` is still 2 and never negative.",
                "`reserved` never exceeds `on_hand` after any sequence of reservations.",
                "Reserving 3 then 2 of 5 units succeeds and leaves `available() == 0`.",
                "Releasing 2 units allows a further reservation of 2.",
                "After committing 2 of 5 units, reserving 4 fails and reserving 3 succeeds.",
                "`OutOfStockError.details[\"available\"]` reports the remaining units.",
                "Two carts each adding 2 units of a 3-unit SKU produce 200 then 409 "
                "(`error == \"out_of_stock\"`).",
                "`GET /api/inventory` never reports negative availability.",
                "Checkout cannot drive `on_hand` below zero.",
                "The pre-existing test suite continues to pass unchanged.",
            ],
            constraints=[
                f"Confine the change to `{inv}`.",
                "Do not change the HTTP status code used for stock failures.",
                "Do not remove existing error detail keys.",
                "Do not alter the seeded stock levels.",
            ],
            relevant_modules=[inv],
            grounded_symbols=[f"{inv}::Inventory.reserve", f"{inv}::Inventory.available"],
            estimated_scope=self.scope,
            technical_assumptions=[
                "Reservations are soft holds that are released or committed explicitly.",
                "The store is single-process and in-memory; no distributed locking is in scope.",
            ],
            test_expectations=[
                "A regression test that reproduces the oversell on the unmodified code.",
                "Invariant tests for `available >= 0` and `reserved <= on_hand`.",
                "Boundary tests for reserving exactly the remaining units, after release and "
                "after commit.",
                "An assertion on the error payload's `available` count.",
                "End-to-end API tests covering the two-cart race and the negative-stock checkout.",
            ],
        )

    def patch(self, ctx: RepoContext, b: Binding) -> List[PatchOp]:
        return [PatchOp(op="replace_once", path=b.paths["inventory"],
                        old=RESERVE_OLD, new=RESERVE_NEW)]

    def tests(self, ctx: RepoContext, b: Binding, task_id: str) -> GeneratedTests:
        src = TEST_HEADER.format(task_id=task_id, recipe=self.recipe_id, category=self.category) + TESTS
        names = [ln.split("(")[0][4:] for ln in src.splitlines() if ln.startswith("def test_")]
        return GeneratedTests(
            path="tests/test_vf_inventory_oversell.py",
            source=src,
            test_names=names,
            scenario_kinds=["bug_reproduction", "invariant", "boundary", "error_payload",
                            "integration", "regression"],
        )
