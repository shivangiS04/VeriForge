"""Built-in recipe library."""

from .base import Binding, Recipe, all_recipes, register  # noqa: F401

from . import (  # noqa: F401,E402
    discount_codes,
    quantity_validation,
    inventory_oversell,
    product_pagination,
    checkout_idempotency,
    digital_shipping,
)
