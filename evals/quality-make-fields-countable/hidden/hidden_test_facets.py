"""Faceting of the invoice-header fields, checked through the public entry points."""

import pytest

from src.counts import build_counts
from src.fields import COUNTABLE_FIELDS
from src.responses import FilterCount
from src.search import validate_count_request, validate_filter_request

CUSTOMER = [
    "customer_code",
    "customer_name",
    "customer_city",
    "customer_province",
    "customer_country",
]
LEFT_ALONE = ["note_text", "total_amount"]

ROWS = [
    {
        "status": "open", "payment_method": "CA", "branch": "W1",
        "customer_code": "K1", "customer_name": "Alpha Foods", "customer_city": "Rivalta",
        "customer_province": "TO", "customer_country": "IT",
        "note_text": "pay by transfer", "total_amount": 1200,
    },
    {
        "status": "open", "payment_method": "CB", "branch": "W1",
        "customer_code": "K1", "customer_name": "Alpha Foods", "customer_city": "Rivalta",
        "customer_province": "TO", "customer_country": "IT",
        "note_text": "split payment", "total_amount": 800,
    },
    {
        "status": "closed", "payment_method": "CA", "branch": "W2",
        "customer_code": "K2", "customer_name": "Beta Books", "customer_city": "Sesto",
        "customer_province": "MI", "customer_country": "IT",
        "note_text": "", "total_amount": 640,
    },
    {
        "status": "closed", "payment_method": "CA", "branch": "W2",
        "customer_code": "K3", "customer_name": "Gamma Toys", "customer_city": "Lyon",
        "customer_province": "RH", "customer_country": "FR",
        "note_text": "", "total_amount": 300,
    },
]

EXPECTED = {
    "customer_code": [("K1", 2), ("K2", 1), ("K3", 1)],
    "customer_name": [("Alpha Foods", 2), ("Beta Books", 1), ("Gamma Toys", 1)],
    "customer_city": [("Lyon", 1), ("Rivalta", 2), ("Sesto", 1)],
    "customer_province": [("MI", 1), ("RH", 1), ("TO", 2)],
    "customer_country": [("FR", 1), ("IT", 3)],
}


@pytest.mark.parametrize("field", CUSTOMER)
def test_every_customer_field_comes_back_with_its_counts(field):
    counts = build_counts(ROWS)
    buckets = getattr(counts, field)
    assert [(bucket.value, bucket.count) for bucket in buckets] == EXPECTED[field]


@pytest.mark.parametrize("field", CUSTOMER)
def test_every_customer_field_can_be_asked_for(field):
    validate_count_request([field])
    validate_filter_request([field])


@pytest.mark.parametrize("field", LEFT_ALONE)
def test_the_excluded_fields_are_still_not_countable(field):
    assert field not in COUNTABLE_FIELDS
    assert field not in FilterCount.model_fields
    with pytest.raises(ValueError):
        validate_count_request([field])


def test_the_response_model_still_matches_the_countable_set():
    assert set(FilterCount.model_fields) == set(COUNTABLE_FIELDS)


def test_the_fields_that_were_already_countable_still_are():
    counts = build_counts(ROWS)
    assert [(bucket.value, bucket.count) for bucket in counts.status] == [("closed", 2), ("open", 2)]
    assert [(bucket.value, bucket.count) for bucket in counts.branch] == [("W1", 2), ("W2", 2)]


def test_an_unknown_field_is_still_rejected():
    with pytest.raises(ValueError):
        validate_count_request(["sales_agent"])
