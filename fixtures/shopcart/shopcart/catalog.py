"""Product catalog with a seeded in-memory store."""

from __future__ import annotations

from typing import Dict, List, Optional

from .models import NotFoundError, Product

SEED_PRODUCTS = [
    Product("SKU-TSHIRT", "Logo T-Shirt", 2499, "apparel", weight_grams=180),
    Product("SKU-HOODIE", "Zip Hoodie", 5999, "apparel", weight_grams=760),
    Product("SKU-MUG", "Ceramic Mug", 1299, "homeware", weight_grams=420),
    Product("SKU-BOTTLE", "Steel Bottle", 2199, "homeware", weight_grams=540),
    Product("SKU-KEYBOARD", "Mech Keyboard", 12900, "electronics", weight_grams=1100),
    Product("SKU-MOUSE", "Wireless Mouse", 4500, "electronics", weight_grams=95),
    Product("SKU-CABLE", "USB-C Cable", 999, "electronics", weight_grams=60),
    Product("SKU-EBOOK", "Design Handbook (PDF)", 1800, "digital", weight_grams=0, digital=True),
    Product("SKU-COURSE", "Video Course", 7900, "digital", weight_grams=0, digital=True),
    Product("SKU-STICKERS", "Sticker Pack", 499, "homeware", weight_grams=25),
    Product("SKU-SOCKS", "Wool Socks", 1599, "apparel", weight_grams=120),
    Product("SKU-LAMP", "Desk Lamp", 3899, "homeware", weight_grams=1400),
]


class Catalog:
    """Read-only product catalog."""

    def __init__(self, products: Optional[List[Product]] = None):
        self._products: Dict[str, Product] = {}
        for product in products if products is not None else SEED_PRODUCTS:
            self._products[product.sku] = product

    def get(self, sku: str) -> Product:
        product = self._products.get(sku)
        if product is None:
            raise NotFoundError(f"unknown sku {sku!r}", sku=sku)
        return product

    def exists(self, sku: str) -> bool:
        return sku in self._products

    def list_products(self, category: Optional[str] = None) -> List[Product]:
        """Return every product, optionally filtered by category.

        Note: this returns the whole catalog in one response.
        """
        items = list(self._products.values())
        if category:
            items = [p for p in items if p.category == category]
        return sorted(items, key=lambda p: p.sku)

    def categories(self) -> List[str]:
        return sorted({p.category for p in self._products.values()})
