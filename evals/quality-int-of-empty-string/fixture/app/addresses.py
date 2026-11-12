"""Delivery addresses, keyed by order.

The nightly extract left-joins them onto the orders, so an order with no address row of its own
arrives with every address column blank.
"""

BLANK_ADDRESS = {"postal_code": "", "city": "", "country": ""}

_ADDRESSES = {
    "SO-24019": {"postal_code": "16121", "city": "Genova", "country": "IT"},
    "SO-24022": {"postal_code": "20154", "city": "Milano", "country": "IT"},
    "SO-24027": {"postal_code": "70173", "city": "Stuttgart", "country": "DE"},
    "SO-24044": {"postal_code": "N/A", "city": "Cork", "country": "IE"},
}


def lookup_delivery(order_id: str) -> dict[str, str]:
    return dict(_ADDRESSES.get(order_id, BLANK_ADDRESS))
