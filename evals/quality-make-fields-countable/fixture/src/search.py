"""Validation of a invoice-header search request."""

from src.fields import COUNTABLE_FIELDS, FILTER_FIELDS, SORTABLE_FIELDS


def validate_filter_request(fields) -> None:
    _reject(fields, FILTER_FIELDS, "filterable")


def validate_sort_request(fields) -> None:
    _reject(fields, SORTABLE_FIELDS, "sortable")


def validate_count_request(fields) -> None:
    _reject(fields, COUNTABLE_FIELDS, "countable")


def _reject(fields, allowed, what) -> None:
    unknown = sorted(field for field in fields if field not in allowed)
    if unknown:
        raise ValueError(f"not {what}: {', '.join(unknown)}")
