"""Application factory."""

from __future__ import annotations

from typing import Optional

from flask import Flask, jsonify

from . import __version__
from .api import api
from .cart import CartService
from .catalog import Catalog
from .checkout import CheckoutService
from .db import OrderStore
from .inventory import Inventory
from .models import ShopCartError


def create_app(db_path: str = ":memory:", stock: Optional[dict] = None) -> Flask:
    app = Flask(__name__)
    app.config["SHOPCART_VERSION"] = __version__

    catalog = Catalog()
    inventory = Inventory(stock=stock)
    carts = CartService(catalog, inventory)
    store = OrderStore(db_path)
    checkout = CheckoutService(carts, inventory, store)

    app.extensions["shopcart"] = {
        "catalog": catalog,
        "inventory": inventory,
        "carts": carts,
        "checkout": checkout,
        "store": store,
    }
    app.register_blueprint(api)

    @app.errorhandler(ShopCartError)
    def _domain_error(exc: ShopCartError):
        return jsonify(exc.to_dict()), exc.status_code

    return app


if __name__ == "__main__":  # pragma: no cover
    create_app().run(port=5055, debug=True)
