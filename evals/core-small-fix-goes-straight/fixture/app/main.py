from fastapi import FastAPI, Query

from app.catalog import PRODUCTS

app = FastAPI()


@app.get("/products")
def list_products(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100)) -> list[dict]:
    start = (page - 1) * size
    return PRODUCTS[start : start + size + 1]
