"""SQLite order persistence."""

from __future__ import annotations

import json
import sqlite3
from typing import Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_id      TEXT PRIMARY KEY,
    cart_id       TEXT NOT NULL,
    lines_json    TEXT NOT NULL,
    subtotal_cents INTEGER NOT NULL,
    shipping_cents INTEGER NOT NULL,
    tax_cents      INTEGER NOT NULL,
    total_cents    INTEGER NOT NULL,
    status         TEXT NOT NULL DEFAULT 'CONFIRMED',
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class OrderStore:
    """Thin persistence layer for orders."""

    def __init__(self, path: str = ":memory:"):
        self.path = path
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def save(self, order) -> None:
        self._conn.execute(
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

    def get(self, order_id: str) -> Optional[Dict]:
        row = self._conn.execute(
            "SELECT * FROM orders WHERE order_id = ?", (order_id,)
        ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_orders(self, cart_id: Optional[str] = None) -> List[Dict]:
        if cart_id:
            rows = self._conn.execute(
                "SELECT * FROM orders WHERE cart_id = ? ORDER BY created_at", (cart_id,)
            ).fetchall()
        else:
            rows = self._conn.execute("SELECT * FROM orders ORDER BY created_at").fetchall()
        return [self._row_to_dict(r) for r in rows]

    def count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"]

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict:
        data = dict(row)
        data["lines"] = json.loads(data.pop("lines_json"))
        return data
