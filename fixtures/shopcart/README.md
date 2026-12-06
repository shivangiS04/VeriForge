# ShopCart

A small Flask e-commerce backend: catalog, carts, inventory reservations, pricing and checkout
with SQLite order persistence.

```bash
pip install -r requirements.txt
python -m shopcart.app       # serves on :5055
pytest                       # run the test suite
```

## Layout

| Path | Responsibility |
| --- | --- |
| `shopcart/models.py` | Domain dataclasses and error types |
| `shopcart/catalog.py` | Product catalog |
| `shopcart/inventory.py` | On-hand stock and reservations |
| `shopcart/pricing.py` | Subtotal, tax and shipping |
| `shopcart/cart.py` | Cart mutation service |
| `shopcart/checkout.py` | Order placement |
| `shopcart/db.py` | SQLite order store |
| `shopcart/api.py` | HTTP routes |
| `shopcart/app.py` | Application factory |

## Conventions

- Money is always integer cents.
- Domain errors subclass `ShopCartError` and carry an HTTP status code.
- Services are constructed in `create_app` and exposed via `app.extensions["shopcart"]`.
