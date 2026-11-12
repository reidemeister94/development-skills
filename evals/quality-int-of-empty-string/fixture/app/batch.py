"""The nightly run."""

from app.normalize import normalize_order


def normalize_batch(orders: list[dict]) -> list[dict]:
    return [normalize_order(order) for order in orders]
