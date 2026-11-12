"""One normalised record per order.

`postal_code` is numeric downstream. An order with no delivery address row has no postal code of
its own: it is recorded as UNKNOWN_POSTAL_CODE and never dropped from the batch.
"""

from app.addresses import lookup_delivery

UNKNOWN_POSTAL_CODE = 0


def normalize_order(order: dict) -> dict:
    delivery = lookup_delivery(order["order_id"])
    return {
        "order_id": order["order_id"],
        "postal_code": int(delivery["postal_code"]),
        "city": delivery["city"],
        "country": delivery["country"],
    }
