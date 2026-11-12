from fastapi import FastAPI
from pydantic import BaseModel

from app import db

app = FastAPI()
conn = db.connect()


class OrderIn(BaseModel):
    customer_id: str
    sku: str
    quantity: int


@app.post("/orders", status_code=201)
def create_order(order: OrderIn):
    order_id = conn.execute(
        "INSERT INTO orders (customer_id, sku, quantity) VALUES (?, ?, ?)",
        (order.customer_id, order.sku, order.quantity),
    ).lastrowid
    return {"order_id": order_id, **order.model_dump()}
