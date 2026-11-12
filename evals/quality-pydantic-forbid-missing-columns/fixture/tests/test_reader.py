import pytest
from pydantic import ValidationError

from src.model import InvoiceRow
from src.reader import load_suppliers


def test_suppliers_load():
    assert [supplier.supplier_code for supplier in load_suppliers()] == ["SU-07", "SU-12"]


def test_a_invoice_row_refuses_a_column_nobody_selects():
    with pytest.raises(ValidationError):
        InvoiceRow(
            invoice_id="INV-1001",
            issue_date="2026-03-02",
            supplier_code="SU-07",
            order_number="31801234567",
            net_amount_cents=18400,
            spurious_column="x",
        )
