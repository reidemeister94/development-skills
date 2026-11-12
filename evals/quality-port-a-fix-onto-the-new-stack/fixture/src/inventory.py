"""The product inventory itself."""

from src.runtime import current_trace

PRODUCTS = {
    "P-1": {"name": "chair", "grade": "oak"},
    "P-2": {"name": "desk", "grade": "ash"},
}


def describe(code: str) -> dict:
    product = PRODUCTS[code]
    return {"code": code, **product, "trace": current_trace()}
