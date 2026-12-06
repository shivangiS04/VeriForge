"""HTTP API for ShopCart (Flask blueprint)."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from .models import ShopCartError, ValidationError

api = Blueprint("api", __name__)


def services():
    return current_app.extensions["shopcart"]


@api.errorhandler(ShopCartError)
def handle_domain_error(exc: ShopCartError):
    return jsonify(exc.to_dict()), exc.status_code


@api.get("/health")
def health():
    return jsonify({"status": "ok", "version": current_app.config.get("SHOPCART_VERSION")})


@api.get("/api/products")
def list_products():
    """Return catalog products, optionally filtered by category."""
    svc = services()
    category = request.args.get("category")
    products = svc["catalog"].list_products(category=category)
    return jsonify({"products": [p.to_dict() for p in products]})


@api.get("/api/products/<sku>")
def get_product(sku: str):
    svc = services()
    return jsonify(svc["catalog"].get(sku).to_dict())


@api.get("/api/inventory")
def inventory_snapshot():
    return jsonify(services()["inventory"].snapshot())


@api.post("/api/carts")
def create_cart():
    cart = services()["carts"].create_cart()
    return jsonify(cart.to_dict()), 201


@api.get("/api/carts/<cart_id>")
def get_cart(cart_id: str):
    return jsonify(services()["carts"].get_cart(cart_id).to_dict())


@api.post("/api/carts/<cart_id>/items")
def add_item(cart_id: str):
    payload = request.get_json(silent=True) or {}
    sku = payload.get("sku")
    if not sku:
        raise ValidationError("field 'sku' is required", field="sku")
    quantity = payload.get("quantity", 1)
    cart = services()["carts"].add_item(cart_id, sku, quantity)
    return jsonify(cart.to_dict()), 200


@api.delete("/api/carts/<cart_id>/items/<sku>")
def remove_item(cart_id: str, sku: str):
    return jsonify(services()["carts"].remove_item(cart_id, sku).to_dict())


@api.get("/api/carts/<cart_id>/quote")
def quote(cart_id: str):
    return jsonify(services()["carts"].quote(cart_id))


@api.post("/api/carts/<cart_id>/checkout")
def checkout(cart_id: str):
    """Place an order for the cart."""
    order = services()["checkout"].place_order(cart_id)
    return jsonify(order.to_dict()), 201


@api.get("/api/orders/<order_id>")
def get_order(order_id: str):
    order = services()["checkout"].get_order(order_id)
    if order is None:
        return jsonify({"error": "not_found", "message": f"unknown order {order_id!r}"}), 404
    return jsonify(order)


@api.get("/api/orders")
def list_orders():
    return jsonify({"orders": services()["checkout"].store.list_orders()})
