"""Cart service: mutate carts while keeping inventory reservations in sync."""

from __future__ import annotations

import uuid
from typing import Dict, Optional

from .catalog import Catalog
from .inventory import Inventory
from .models import Cart, CartItem, NotFoundError
from .pricing import price_cart


class CartService:
    """In-memory cart store."""

    def __init__(self, catalog: Catalog, inventory: Inventory):
        self.catalog = catalog
        self.inventory = inventory
        self._carts: Dict[str, Cart] = {}

    def create_cart(self, cart_id: Optional[str] = None) -> Cart:
        cart_id = cart_id or f"cart_{uuid.uuid4().hex[:12]}"
        cart = Cart(cart_id=cart_id)
        self._carts[cart_id] = cart
        return cart

    def get_cart(self, cart_id: str) -> Cart:
        cart = self._carts.get(cart_id)
        if cart is None:
            raise NotFoundError(f"unknown cart {cart_id!r}", cart_id=cart_id)
        return cart

    def add_item(self, cart_id: str, sku: str, quantity: int = 1) -> Cart:
        """Add `quantity` units of `sku` to the cart.

        Quantity is taken as supplied by the caller.
        """
        cart = self.get_cart(cart_id)
        product = self.catalog.get(sku)
        self.inventory.reserve(sku, quantity)
        existing = cart.find(sku)
        if existing is not None:
            existing.quantity = existing.quantity + quantity
        else:
            cart.items.append(
                CartItem(sku=sku, quantity=quantity, unit_price_cents=product.unit_price_cents)
            )
        return cart

    def remove_item(self, cart_id: str, sku: str) -> Cart:
        cart = self.get_cart(cart_id)
        existing = cart.find(sku)
        if existing is None:
            raise NotFoundError(f"{sku!r} is not in cart {cart_id!r}", sku=sku, cart_id=cart_id)
        self.inventory.release(sku, existing.quantity)
        cart.items = [i for i in cart.items if i.sku != sku]
        return cart

    def clear(self, cart_id: str) -> Cart:
        cart = self.get_cart(cart_id)
        for item in list(cart.items):
            self.inventory.release(item.sku, item.quantity)
        cart.items = []
        return cart

    def quote(self, cart_id: str) -> Dict[str, int]:
        """Price breakdown for the cart without placing an order."""
        cart = self.get_cart(cart_id)
        return price_cart(cart.items)
