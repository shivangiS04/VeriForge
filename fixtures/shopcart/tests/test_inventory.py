import pytest

from shopcart.inventory import Inventory
from shopcart.models import OutOfStockError, ValidationError


def test_reserve_reduces_available():
    inv = Inventory({"X": 10})
    inv.reserve("X", 3)
    assert inv.available("X") == 7


def test_reserve_rejects_zero():
    with pytest.raises(ValidationError):
        Inventory({"X": 10}).reserve("X", 0)


def test_reserve_beyond_on_hand_raises():
    with pytest.raises(OutOfStockError):
        Inventory({"X": 2}).reserve("X", 3)


def test_release_is_floored_at_zero():
    inv = Inventory({"X": 5})
    inv.reserve("X", 1)
    inv.release("X", 4)
    assert inv.reserved("X") == 0


def test_commit_decrements_on_hand():
    inv = Inventory({"X": 5})
    inv.reserve("X", 2)
    inv.commit("X", 2)
    assert inv.on_hand("X") == 3
    assert inv.reserved("X") == 0


def test_inventory_endpoint(client):
    assert client.get("/api/inventory").get_json()["SKU-LAMP"]["on_hand"] == 3
