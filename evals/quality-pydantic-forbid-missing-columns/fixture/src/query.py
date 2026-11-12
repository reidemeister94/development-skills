"""The SELECT blocks shared by every reader."""

INVOICE_COLUMNS = [
    "invoice_id",
    "issue_date",
    "supplier_code",
    "order_number",
    "net_amount_cents",
    "tax_code",
    "cost_center",
    "po_reference",
]

SUPPLIER_COLUMNS = [
    "supplier_code",
    "supplier_name",
    "payment_terms",
]


def invoice_query() -> str:
    return "SELECT " + ", ".join(INVOICE_COLUMNS) + " FROM invoice"


def supplier_query() -> str:
    return "SELECT " + ", ".join(SUPPLIER_COLUMNS) + " FROM supplier"
