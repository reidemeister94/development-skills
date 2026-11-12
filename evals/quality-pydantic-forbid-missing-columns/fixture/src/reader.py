"""Readers: every row is validated before the API returns it."""

from src.model import InvoiceRow, SupplierRow
from src.source import fetch_invoices, fetch_suppliers


def load_invoices() -> list[InvoiceRow]:
    return [InvoiceRow(**row) for row in fetch_invoices()]


def load_suppliers() -> list[SupplierRow]:
    return [SupplierRow(**row) for row in fetch_suppliers()]
