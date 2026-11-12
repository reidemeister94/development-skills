"""In-memory stand-in for the reporting database: one tuple per selected column."""

from src.query import INVOICE_COLUMNS, SUPPLIER_COLUMNS

_INVOICE_ROWS = [
    ("INV-1001", "2026-03-02", "SU-07", "31801234567", 18400, "TX-88213", "Genova", "PO-4471"),
    ("INV-1002", "2026-03-02", "SU-07", "31801234568", 21050, " ", " ", None),
    ("INV-1003", "2026-03-03", "SU-12", "31809911002", 9600, "TX-88400", " ", None),
]

_SUPPLIER_ROWS = [
    ("SU-07", "Northline Supplies", "net30"),
    ("SU-12", "Vallarsa Forniture", "net60"),
]


def fetch_invoices() -> list[dict]:
    return [dict(zip(INVOICE_COLUMNS, row, strict=True)) for row in _INVOICE_ROWS]


def fetch_suppliers() -> list[dict]:
    return [dict(zip(SUPPLIER_COLUMNS, row, strict=True)) for row in _SUPPLIER_ROWS]
