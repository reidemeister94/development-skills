"""Response models of the invoice-header search API."""

from pydantic import BaseModel, Field


class FacetValue(BaseModel):
    """One value of a countable field and how many rows carry it."""

    value: str
    count: int


class FilterCount(BaseModel):
    """Counts per value, one list per countable field."""

    status: list[FacetValue] = Field(default_factory=list)
    payment_method: list[FacetValue] = Field(default_factory=list)
    branch: list[FacetValue] = Field(default_factory=list)
