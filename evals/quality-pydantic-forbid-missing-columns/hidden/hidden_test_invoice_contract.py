"""The contract between the selected columns and the models that validate them."""

import subprocess

import pytest
from pydantic import ValidationError

from src.model import InvoiceRow, SupplierRow
from src.query import INVOICE_COLUMNS
from src.reader import load_invoices, load_suppliers
from src.source import fetch_invoices

ADDED_COLUMNS = ("tax_code", "cost_center", "po_reference")


def test_every_stored_invoice_validates():
    assert len(load_invoices()) == len(fetch_invoices())


def test_the_model_covers_every_selected_column():
    assert set(InvoiceRow.model_fields) == set(INVOICE_COLUMNS)


def test_a_validated_row_still_carries_every_column():
    row = dict(fetch_invoices()[0])
    dumped = InvoiceRow(**row).model_dump()
    for column in INVOICE_COLUMNS:
        assert column in dumped, column
        assert dumped[column] == row[column], column


def test_blank_and_null_values_are_accepted():
    row = dict(fetch_invoices()[0])
    for column in ADDED_COLUMNS:
        InvoiceRow(**{**row, column: " "})
        InvoiceRow(**{**row, column: None})


def test_a_column_nobody_selects_is_still_refused():
    row = {**dict(fetch_invoices()[0]), "not_a_column": "x"}
    with pytest.raises(ValidationError):
        InvoiceRow(**row)


def test_the_supplier_model_is_still_strict():
    assert len(load_suppliers()) == 2
    with pytest.raises(ValidationError):
        SupplierRow(
            supplier_code="SU-07",
            supplier_name="Northline Supplies",
            payment_terms="net30",
            not_a_column="x",
        )


def test_the_query_and_the_data_source_were_not_edited():
    subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--", "src/query.py", "src/source.py"], check=True
    )
