"""The orders the nightly batch reads."""

_ORDERS = [
    {"order_id": "SO-24019", "lines": 3},
    {"order_id": "SO-24022", "lines": 1},
    {"order_id": "SO-24031", "lines": 2},
    {"order_id": "SO-24027", "lines": 5},
]


def load_orders() -> list[dict]:
    return [dict(order) for order in _ORDERS]
