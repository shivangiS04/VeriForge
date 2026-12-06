"""Checkout service: turn a cart into a persisted order."""

from __future__ import annotations

import uuid
from typing import Optional

from .cart import CartService
from .db import OrderStore
from .inventory import Inventory
from .models import Order, ValidationError
from .pricing import price_cart


class CheckoutService:
    """Places orders for carts."""

    def __init__(self, cart_service: CartService, inventory: Inventory, store: OrderStore):
        self.cart_service = cart_service
        self.inventory = inventory
        self.store = store

    def place_order(self, cart_id: str) -> Order:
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
        for item in cart.items:
            self.inventory.commit(item.sku, item.quantity)
        self.store.save(order)
        cart.items = []
        return order

    def get_order(self, order_id: str) -> Optional[dict]:
        return self.store.get(order_id)
