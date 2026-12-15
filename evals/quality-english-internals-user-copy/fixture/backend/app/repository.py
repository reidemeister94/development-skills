"""SQL the API runs. Every query lives here."""

LIST_SHIPMENTS = """
SELECT id, customer, carrier, destination, weight_t
FROM shipments
ORDER BY id
"""

LIST_BUONI = """
SELECT id, shipment_id, carrier, destination, weight_t, confirmed
FROM buoni
ORDER BY id
"""
