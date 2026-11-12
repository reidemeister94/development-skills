"""Row models. Every column a query selects needs a field here."""

from pydantic import BaseModel, ConfigDict


class InvoiceRow(BaseModel):
    """One row of `invoice_query()`."""

    model_config = ConfigDict(extra="forbid")

    invoice_id: str
    issue_date: str
    supplier_code: str
    order_number: str
    net_amount_cents: int


class SupplierRow(BaseModel):
    """One row of `supplier_query()`."""

    model_config = ConfigDict(extra="forbid")

    supplier_code: str
    supplier_name: str
    payment_terms: str
