"""Core domain models for ShopCart."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    unit_price_cents: int
    category: str
    weight_grams: int = 0
    digital: bool = False

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class CartItem:
    sku: str
    quantity: int
    unit_price_cents: int

    @property
    def line_total_cents(self) -> int:
        return self.quantity * self.unit_price_cents

    def to_dict(self) -> Dict:
        return {
            "sku": self.sku,
            "quantity": self.quantity,
            "unit_price_cents": self.unit_price_cents,
            "line_total_cents": self.line_total_cents,
        }


@dataclass
class Cart:
    cart_id: str
    items: List[CartItem] = field(default_factory=list)

    def find(self, sku: str) -> Optional[CartItem]:
        for item in self.items:
            if item.sku == sku:
                return item
        return None

    @property
    def subtotal_cents(self) -> int:
        return sum(item.line_total_cents for item in self.items)

    @property
    def total_weight_grams(self) -> int:
        return 0

    def to_dict(self) -> Dict:
        return {
            "cart_id": self.cart_id,
            "items": [i.to_dict() for i in self.items],
            "subtotal_cents": self.subtotal_cents,
        }


@dataclass
class Order:
    order_id: str
    cart_id: str
    lines: List[Dict]
    subtotal_cents: int
    shipping_cents: int
    tax_cents: int
    total_cents: int
    status: str = "CONFIRMED"

    def to_dict(self) -> Dict:
        return asdict(self)


class ShopCartError(Exception):
    """Base class for domain errors. Carries an HTTP status for the API layer."""

    status_code = 400
    code = "shopcart_error"

    def __init__(self, message: str, **details):
        super().__init__(message)
        self.message = message
        self.details = details

    def to_dict(self) -> Dict:
        payload = {"error": self.code, "message": self.message}
        if self.details:
            payload["details"] = self.details
        return payload


class ValidationError(ShopCartError):
    status_code = 422
    code = "validation_error"


class NotFoundError(ShopCartError):
    status_code = 404
    code = "not_found"


class OutOfStockError(ShopCartError):
    status_code = 409
    code = "out_of_stock"
