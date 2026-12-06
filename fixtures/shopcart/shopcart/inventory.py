"""Inventory tracking: on-hand stock and soft reservations."""

from __future__ import annotations

from typing import Dict, Optional

from .models import OutOfStockError, ValidationError

DEFAULT_STOCK = {
    "SKU-TSHIRT": 40,
    "SKU-HOODIE": 12,
    "SKU-MUG": 25,
    "SKU-BOTTLE": 18,
    "SKU-KEYBOARD": 5,
    "SKU-MOUSE": 9,
    "SKU-CABLE": 60,
    "SKU-EBOOK": 9999,
    "SKU-COURSE": 9999,
    "SKU-STICKERS": 200,
    "SKU-SOCKS": 30,
    "SKU-LAMP": 3,
}


class Inventory:
    """Tracks on-hand units and units reserved by in-flight carts."""

    def __init__(self, stock: Optional[Dict[str, int]] = None):
        self._on_hand: Dict[str, int] = dict(stock if stock is not None else DEFAULT_STOCK)
        self._reserved: Dict[str, int] = {}

    def on_hand(self, sku: str) -> int:
        return self._on_hand.get(sku, 0)

    def reserved(self, sku: str) -> int:
        return self._reserved.get(sku, 0)

    def available(self, sku: str) -> int:
        return self.on_hand(sku) - self.reserved(sku)

    def reserve(self, sku: str, quantity: int) -> None:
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

    def release(self, sku: str, quantity: int) -> None:
        self._reserved[sku] = max(0, self.reserved(sku) - quantity)

    def commit(self, sku: str, quantity: int) -> None:
        """Convert a reservation into a real stock decrement."""
        self._reserved[sku] = max(0, self.reserved(sku) - quantity)
        self._on_hand[sku] = self.on_hand(sku) - quantity

    def snapshot(self) -> Dict[str, Dict[str, int]]:
        skus = set(self._on_hand) | set(self._reserved)
        return {
            sku: {
                "on_hand": self.on_hand(sku),
                "reserved": self.reserved(sku),
                "available": self.available(sku),
            }
            for sku in sorted(skus)
        }
