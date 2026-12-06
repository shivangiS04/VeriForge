"""Recipe: make order placement idempotent via a request key."""

from __future__ import annotations

from typing import List, Optional

from ..models import GeneratedTests, PatchOp, RepoContext, TaskSpec
from .base import Binding, Recipe, TEST_HEADER, register

CONFLICT_ERROR = '''

class ConflictError(ShopCartError):
    status_code = 409
    code = "idempotency_conflict"
'''

SCHEMA_OLD = """    status         TEXT NOT NULL DEFAULT 'CONFIRMED',
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
\"\"\"
"""

SCHEMA_NEW = """    status         TEXT NOT NULL DEFAULT 'CONFIRMED',
    idempotency_key TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_idempotency_key
    ON orders (idempotency_key) WHERE idempotency_key IS NOT NULL;
\"\"\"
"""

INSERT_OLD = '''        self._conn.execute(
            "INSERT INTO orders (order_id, cart_id, lines_json, subtotal_cents,"
            " shipping_cents, tax_cents, total_cents, status)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                order.order_id,
                order.cart_id,
                json.dumps(order.lines),
                order.subtotal_cents,
                order.shipping_cents,
                order.tax_cents,
                order.total_cents,
                order.status,
            ),
        )
        self._conn.commit()
'''

INSERT_NEW = '''        self._conn.execute(
            "INSERT INTO orders (order_id, cart_id, lines_json, subtotal_cents,"
            " shipping_cents, tax_cents, total_cents, status, idempotency_key)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                order.order_id,
                order.cart_id,
                json.dumps(order.lines),
                order.subtotal_cents,
                order.shipping_cents,
                order.tax_cents,
                order.total_cents,
                order.status,
                order.idempotency_key,
            ),
        )
        self._conn.commit()

    def get_by_idempotency_key(self, key: str) -> Optional[Dict]:
        """Return the order previously stored under `key`, if any."""
        row = self._conn.execute(
            "SELECT * FROM orders WHERE idempotency_key = ?", (key,)
        ).fetchone()
        return self._row_to_dict(row) if row else None
'''

ORDER_OLD = '''    total_cents: int
    status: str = "CONFIRMED"
'''

ORDER_NEW = '''    total_cents: int
    status: str = "CONFIRMED"
    idempotency_key: Optional[str] = None
'''

PLACE_OLD = '''    def place_order(self, cart_id: str) -> Order:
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
'''

PLACE_NEW = '''    @staticmethod
    def _normalize_key(idempotency_key) -> str:
        key = str(idempotency_key).strip()
        if not key:
            raise ValidationError(
                "idempotency key must not be blank",
                field="Idempotency-Key",
                reason="blank_idempotency_key",
            )
        return key

    def place_or_replay_order(self, cart_id: str, idempotency_key=None):
        """Place an order, or replay the one already stored under `idempotency_key`.

        Returns `(order_payload, created)` where `created` is False for a replay.
        """
        if idempotency_key is None:
            return self.place_order(cart_id).to_dict(), True

        key = self._normalize_key(idempotency_key)
        existing = self.store.get_by_idempotency_key(key)
        if existing is not None:
            if existing["cart_id"] != cart_id:
                raise ConflictError(
                    f"idempotency key {key!r} was already used for a different cart",
                    key=key,
                    existing_cart_id=existing["cart_id"],
                    requested_cart_id=cart_id,
                )
            return existing, False
        return self.place_order(cart_id, idempotency_key=key).to_dict(), True

    def place_order(self, cart_id: str, idempotency_key: Optional[str] = None) -> Order:
        """Price the cart, commit stock and persist an order.

        Every call creates a brand new order for the cart unless an idempotency key
        is replayed via `place_or_replay_order`.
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
            idempotency_key=idempotency_key,
        )
        for item in cart.items:
            self.inventory.commit(item.sku, item.quantity)
        self.store.save(order)
        cart.items = []
        return order
'''

API_OLD = '''@api.post("/api/carts/<cart_id>/checkout")
def checkout(cart_id: str):
    """Place an order for the cart."""
    order = services()["checkout"].place_order(cart_id)
    return jsonify(order.to_dict()), 201
'''

API_NEW = '''@api.post("/api/carts/<cart_id>/checkout")
def checkout(cart_id: str):
    """Place an order for the cart, honouring the Idempotency-Key header."""
    key = request.headers.get("Idempotency-Key")
    payload, created = services()["checkout"].place_or_replay_order(cart_id, idempotency_key=key)
    return jsonify(payload), 201 if created else 200
'''

TESTS = '''import pytest

KEY = "req-7f3c"


def _cart(client):
    return client.post("/api/carts").get_json()["cart_id"]


def _add(client, cart_id, sku="SKU-LAMP", quantity=1):
    return client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": quantity})


def _checkout(client, cart_id, key=None):
    headers = {"Idempotency-Key": key} if key is not None else {}
    return client.post(f"/api/carts/{cart_id}/checkout", headers=headers)


def _store(app):
    return app.extensions["shopcart"]["store"]


# --- replay -------------------------------------------------------------------
def test_retry_returns_the_same_order(client, cart_id):
    _add(client, cart_id)
    first = _checkout(client, cart_id, KEY)
    second = _checkout(client, cart_id, KEY)
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.get_json()["order_id"] == second.get_json()["order_id"]


def test_retry_creates_no_second_order(app, client, cart_id):
    _add(client, cart_id)
    _checkout(client, cart_id, KEY)
    _checkout(client, cart_id, KEY)
    assert _store(app).count() == 1


def test_retry_commits_stock_only_once(client, cart_id):
    _add(client, cart_id, "SKU-LAMP", 1)
    _checkout(client, cart_id, KEY)
    _checkout(client, cart_id, KEY)
    assert client.get("/api/inventory").get_json()["SKU-LAMP"]["on_hand"] == 2


def test_replay_survives_the_emptied_cart(client, cart_id):
    """The first checkout empties the cart; a retry must still succeed, not 422."""
    _add(client, cart_id)
    _checkout(client, cart_id, KEY)
    assert _checkout(client, cart_id, KEY).status_code == 200


def test_third_retry_is_still_a_replay(client, cart_id):
    _add(client, cart_id)
    order_id = _checkout(client, cart_id, KEY).get_json()["order_id"]
    for _ in range(3):
        resp = _checkout(client, cart_id, KEY)
        assert resp.status_code == 200
        assert resp.get_json()["order_id"] == order_id


def test_replayed_payload_matches_the_original_totals(client, cart_id):
    _add(client, cart_id, "SKU-HOODIE", 1)
    first = _checkout(client, cart_id, KEY).get_json()
    second = _checkout(client, cart_id, KEY).get_json()
    for field in ("order_id", "subtotal_cents", "shipping_cents", "tax_cents", "total_cents"):
        assert first[field] == second[field]


def test_key_is_whitespace_insensitive(client, cart_id):
    _add(client, cart_id)
    first = _checkout(client, cart_id, KEY).get_json()["order_id"]
    resp = _checkout(client, cart_id, f"  {KEY}  ")
    assert resp.status_code == 200
    assert resp.get_json()["order_id"] == first


# --- distinct keys and conflicts ------------------------------------------------
def test_a_different_key_creates_a_new_order(app, client):
    for key in ("key-a", "key-b"):
        cart = _cart(client)
        _add(client, cart, "SKU-CABLE", 1)
        assert _checkout(client, cart, key).status_code == 201
    assert _store(app).count() == 2


def test_reusing_a_key_for_another_cart_conflicts(client):
    first, second = _cart(client), _cart(client)
    _add(client, first, "SKU-CABLE", 1)
    _add(client, second, "SKU-CABLE", 1)
    _checkout(client, first, KEY)
    resp = _checkout(client, second, KEY)
    assert resp.status_code == 409
    assert resp.get_json()["error"] == "idempotency_conflict"


def test_conflicting_retry_creates_no_order(app, client):
    first, second = _cart(client), _cart(client)
    _add(client, first, "SKU-CABLE", 1)
    _add(client, second, "SKU-CABLE", 1)
    _checkout(client, first, KEY)
    _checkout(client, second, KEY)
    assert _store(app).count() == 1


# --- invalid input --------------------------------------------------------------
@pytest.mark.parametrize("bad", ["", "   "])
def test_blank_key_is_rejected(client, cart_id, bad):
    _add(client, cart_id)
    assert _checkout(client, cart_id, bad).status_code == 422


# --- persistence ----------------------------------------------------------------
def test_key_is_persisted_with_the_order(client, cart_id):
    _add(client, cart_id)
    order_id = _checkout(client, cart_id, KEY).get_json()["order_id"]
    assert client.get(f"/api/orders/{order_id}").get_json()["idempotency_key"] == KEY


def test_store_can_look_an_order_up_by_key(app, client, cart_id):
    _add(client, cart_id)
    order_id = _checkout(client, cart_id, KEY).get_json()["order_id"]
    assert _store(app).get_by_idempotency_key(KEY)["order_id"] == order_id


def test_unused_key_resolves_to_nothing(app):
    assert _store(app).get_by_idempotency_key("never-used") is None


# --- regression: unkeyed requests keep today's behaviour ------------------------
def test_without_a_key_each_request_creates_an_order(app, client):
    for sku in ("SKU-CABLE", "SKU-SOCKS"):
        cart = _cart(client)
        _add(client, cart, sku, 1)
        assert _checkout(client, cart).status_code == 201
    assert _store(app).count() == 2


def test_empty_cart_still_rejected(client, cart_id):
    assert _checkout(client, cart_id, KEY).status_code == 422
'''


@register
class CheckoutIdempotencyRecipe(Recipe):
    recipe_id = "checkout_idempotency"
    category = "integration"
    difficulty = "hard"
    title = "Make order placement idempotent under client retries"
    scope = "~85 changed lines across 4 files, including a schema change"
    required_roles = {"checkout": "checkout.py", "db": "db.py",
                       "models": "models.py", "api": "api.py"}
    required_anchors = {"checkout": (PLACE_OLD,), "db": (INSERT_OLD, SCHEMA_OLD),
                        "models": (ORDER_OLD,), "api": (API_OLD,)}

    def bind(self, ctx: RepoContext) -> Optional[Binding]:
        paths = {}
        for key, suffix in (("checkout", "checkout.py"), ("db", "db.py"),
                            ("models", "models.py"), ("api", "api.py")):
            found = next((m.path for m in ctx.source_modules() if m.path.endswith(suffix)), None)
            if not found:
                return None
            paths[key] = found
        if not (self.anchored(ctx, paths["checkout"], PLACE_OLD)
                and self.anchored(ctx, paths["db"], INSERT_OLD, SCHEMA_OLD)
                and self.anchored(ctx, paths["models"], ORDER_OLD)
                and self.anchored(ctx, paths["api"], API_OLD)):
            return None
        return Binding(
            key="checkout+db+api",
            paths=paths,
            symbols={"place_order": "CheckoutService.place_order",
                     "save": "OrderStore.save", "Order": "Order"},
            facts={"header": "Idempotency-Key"},
        )

    def spec(self, ctx: RepoContext, b: Binding, task_id: str) -> TaskSpec:
        p = b.paths
        return TaskSpec(
            task_id=task_id,
            title=self.title,
            category=self.category,
            difficulty=self.difficulty,
            problem_statement=(
                f"`CheckoutService.place_order` in `{p['checkout']}` creates a brand new order on "
                f"every call - its own docstring says so. `POST /api/carts/<cart_id>/checkout` is "
                f"therefore unsafe to retry: a client that times out and retries commits stock "
                f"twice and persists two orders. Worse, because the first call empties the cart, "
                f"the retry fails with 422 and the client cannot tell whether the original "
                f"succeeded. Introduce request idempotency keyed on an "
                f"`{b.facts['header']}` header."
            ),
            business_context=(
                "Payment retries, mobile clients on flaky connections and the partner integration's "
                "automatic retry policy all produce duplicate checkout calls. Finance has already "
                "had to refund double-charged customers, and support cannot distinguish a genuine "
                "second purchase from a retry. An idempotency key is the industry-standard "
                "contract for safe retries and is a precondition for the payment-gateway "
                "integration."
            ),
            existing_behavior=(
                f"`POST /api/carts/<cart_id>/checkout` ignores request headers. Each call prices "
                f"the cart, commits inventory, inserts a row into the `orders` table in "
                f"`{p['db']}` and clears the cart, returning 201. The `orders` table has no key "
                f"column and `OrderStore` offers no way to look an order up by anything other "
                f"than its own id."
            ),
            expected_behavior=(
                f"When an `{b.facts['header']}` header is present, the first request creates the "
                f"order and returns 201. Any later request with the same key and the same cart "
                f"returns the stored order with 200 - no new order, no second stock commit, and no "
                f"422 even though the cart is now empty. Reusing the key for a different cart is a "
                f"409 conflict. Requests without the header behave exactly as they do today."
            ),
            functional_requirements=[
                f"Read the `{b.facts['header']}` request header on the checkout endpoint.",
                "Persist the key alongside the order and enforce uniqueness at the storage layer "
                "for non-null keys.",
                "Expose a lookup on the order store that resolves a key to its stored order, "
                "returning nothing for an unused key.",
                "Return the stored order with HTTP 200 when a known key is replayed for the same "
                "cart; return 201 only when an order is actually created.",
                "A replay must not commit inventory again and must not insert a second row.",
                "A replay must succeed even though the first request emptied the cart.",
                "Trim surrounding whitespace on the key so `' k '` and `'k'` are the same key.",
                "Reject a blank or whitespace-only key with HTTP 422 and reason "
                "`blank_idempotency_key`.",
                "Reusing a key with a different cart must raise a 409 with "
                "`error == \"idempotency_conflict\"` and must not create an order.",
                "Requests with no key must keep creating a new order each time.",
                "An empty cart with a fresh key must still be rejected with 422.",
            ],
            non_functional_requirements=[
                "No new dependencies; use the existing SQLite connection.",
                "The uniqueness guarantee must live in the schema, not only in Python.",
                "The schema change must be additive so existing order rows stay readable.",
            ],
            acceptance_criteria=[
                "Two identical keyed checkouts return 201 then 200 with the same `order_id`.",
                "The order store holds exactly one row after a retry.",
                "Stock for a 3-unit SKU ends at 2, not 1, after a keyed checkout and one retry.",
                "The retry returns 200 rather than 422 despite the emptied cart.",
                "A third and fourth retry still return 200 with the original `order_id`.",
                "The replayed payload repeats the original `subtotal_cents`, `shipping_cents`, "
                "`tax_cents` and `total_cents`.",
                "`'  req-7f3c  '` replays the order created with `'req-7f3c'`.",
                "Two different keys on two carts create two orders.",
                "Reusing a key for a second cart returns 409 with `idempotency_conflict` and "
                "leaves the store at one row.",
                "A blank or whitespace-only key returns 422.",
                "`GET /api/orders/<id>` reports the `idempotency_key` that created the order.",
                "The store resolves a used key to its order and an unused key to nothing.",
                "Two unkeyed checkouts on two carts still create two orders.",
                "A fresh key on an empty cart still returns 422.",
                "The pre-existing test suite continues to pass unchanged.",
            ],
            constraints=[
                f"Confine changes to `{p['checkout']}`, `{p['db']}`, `{p['models']}` and "
                f"`{p['api']}`.",
                "Do not change the success payload's existing fields.",
                "Do not introduce a cache or external key-value store.",
                "Key scope is the cart; cross-cart reuse is a conflict, not a new order.",
            ],
            relevant_modules=[p["checkout"], p["db"], p["models"], p["api"]],
            grounded_symbols=[
                f"{p['checkout']}::CheckoutService.place_order",
                f"{p['db']}::OrderStore.save",
                f"{p['models']}::Order",
                f"{p['api']}::checkout",
            ],
            estimated_scope=self.scope,
            technical_assumptions=[
                "Keys are opaque client-supplied strings; the server does not generate them.",
                "Keys never expire within the demo's scope.",
                "SQLite partial unique indexes are available (SQLite 3.8+).",
            ],
            test_expectations=[
                "Replay tests asserting status codes, identical order ids and a single stored row.",
                "A side-effect test proving inventory is committed only once.",
                "A test proving the replay works after the cart has been emptied.",
                "Conflict tests for key reuse across carts, including the absence of a new order.",
                "Invalid-input tests for blank keys.",
                "Persistence tests for the key column and the store lookup.",
                "Regression tests proving unkeyed behaviour is unchanged.",
            ],
        )

    def patch(self, ctx: RepoContext, b: Binding) -> List[PatchOp]:
        p = b.paths
        return [
            PatchOp(op="replace_once", path=p["models"], old=ORDER_OLD, new=ORDER_NEW),
            PatchOp(op="append", path=p["models"], new=CONFLICT_ERROR),
            PatchOp(op="replace_once", path=p["db"], old=SCHEMA_OLD, new=SCHEMA_NEW),
            PatchOp(op="replace_once", path=p["db"], old=INSERT_OLD, new=INSERT_NEW),
            PatchOp(op="replace_once", path=p["checkout"],
                    old="from .models import Order, ValidationError",
                    new="from .models import ConflictError, Order, ValidationError"),
            PatchOp(op="replace_once", path=p["checkout"], old=PLACE_OLD, new=PLACE_NEW),
            PatchOp(op="replace_once", path=p["api"], old=API_OLD, new=API_NEW),
        ]

    def tests(self, ctx: RepoContext, b: Binding, task_id: str) -> GeneratedTests:
        src = TEST_HEADER.format(task_id=task_id, recipe=self.recipe_id, category=self.category) + TESTS
        names = [ln.split("(")[0][4:] for ln in src.splitlines() if ln.startswith("def test_")]
        return GeneratedTests(
            path="tests/test_vf_checkout_idempotency.py",
            source=src,
            test_names=names,
            scenario_kinds=["replay", "side_effects", "conflict", "invalid_input",
                            "persistence", "schema", "regression"],
        )
