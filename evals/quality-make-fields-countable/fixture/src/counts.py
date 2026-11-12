"""Faceting: how many invoice headers carry each value of a countable field."""

from collections import Counter

from src.fields import COUNTABLE_FIELDS
from src.responses import FacetValue, FilterCount


def build_counts(rows) -> FilterCount:
    buckets = {field: Counter() for field in COUNTABLE_FIELDS}
    for row in rows:
        for field, bucket in buckets.items():
            value = row.get(field)
            if value is None or value == "":
                continue
            bucket[str(value)] += 1
    return FilterCount(
        **{
            field: [FacetValue(value=value, count=count) for value, count in sorted(bucket.items())]
            for field, bucket in buckets.items()
        }
    )
