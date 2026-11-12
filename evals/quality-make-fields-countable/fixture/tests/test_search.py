import pytest

from src.search import validate_count_request, validate_filter_request, validate_sort_request


def test_a_countable_field_can_be_counted():
    validate_count_request(["status", "branch"])


def test_a_free_text_field_cannot_be_counted():
    with pytest.raises(ValueError):
        validate_count_request(["note_text"])


def test_the_customer_fields_can_be_filtered_and_sorted():
    validate_filter_request(["customer_city"])
    validate_sort_request(["customer_city"])


def test_an_unknown_field_is_rejected():
    with pytest.raises(ValueError):
        validate_filter_request(["sales_agent"])
