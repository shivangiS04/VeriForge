"""VeriForge acceptance tests - VF-INVENTORY-OVERSELL-6ee11f60

GENERATED ARTEFACT. These tests are derived from the task's acceptance criteria and
exercise observable behaviour only (HTTP responses, returned values, persisted state).
They must FAIL on the unmodified repository and PASS on the reference implementation.

recipe: inventory_oversell
category: bug_fix
"""

import pytest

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
