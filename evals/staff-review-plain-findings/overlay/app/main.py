import hashlib
import json
import threading

from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel

from app import db

app = FastAPI()
conn = db.connect()

# The mobile app retries for at most 2 minutes, so one day covers every retry.
KEY_TTL = "-24 hours"

# All request threads share one SQLite connection, and a connection holds one
# transaction, so this lock lets one order request at a time use it.
_write_lock = threading.Lock()


class OrderIn(BaseModel):
    customer_id: str
    sku: str
    quantity: int


def _fingerprint(order: OrderIn) -> str:
    # The customer and the product identify the order line.
    identity = {"customer_id": order.customer_id, "sku": order.sku}
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def _order_for_key(key: str, order: OrderIn) -> tuple[int, bool]:
    """Return the order id for this key and whether it already existed."""
    request_hash = _fingerprint(order)
    conn.execute("DELETE FROM idempotency_keys WHERE created_at < datetime('now', ?)", (KEY_TTL,))
    row = conn.execute(
        "SELECT request_hash, order_id FROM idempotency_keys WHERE key = ?", (key,)
    ).fetchone()
    if row:
        if row[0] != request_hash:
            raise HTTPException(409, "Idempotency-Key already used for a different order")
        return row[1], True
    order_id = conn.execute(
        "INSERT INTO orders (customer_id, sku, quantity) VALUES (?, ?, ?)",
        (order.customer_id, order.sku, order.quantity),
    ).lastrowid
    conn.execute(
        "INSERT INTO idempotency_keys (key, request_hash, order_id) VALUES (?, ?, ?)",
        (key, request_hash, order_id),
    )
    return order_id, False


@app.post("/orders", status_code=201)
def create_order(order: OrderIn, response: Response, idempotency_key: str = Header()):
    # Two requests with the same key must not both miss the lookup and insert two orders.
    with _write_lock:
        conn.execute("BEGIN IMMEDIATE")
        try:
            order_id, replayed = _order_for_key(idempotency_key, order)
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        customer_id, sku, quantity = conn.execute(
            "SELECT customer_id, sku, quantity FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
    if replayed:
        response.status_code = 200
        response.headers["Idempotent-Replayed"] = "true"
    return {"order_id": order_id, "customer_id": customer_id, "sku": sku, "quantity": quantity}
