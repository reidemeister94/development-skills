from src.counts import build_counts
from src.fields import COUNTABLE_FIELDS
from src.responses import FilterCount

ROWS = [
    {"status": "open", "payment_method": "CA", "branch": "W1", "customer_city": "Rivalta"},
    {"status": "open", "payment_method": "CB", "branch": "W1", "customer_city": "Rivalta"},
    {"status": "closed", "payment_method": "CA", "branch": "W2", "customer_city": "Sesto"},
]


def test_the_response_model_covers_every_countable_field():
    assert set(FilterCount.model_fields) == set(COUNTABLE_FIELDS)


def test_counts_group_the_rows_by_value():
    counts = build_counts(ROWS)
    assert [(bucket.value, bucket.count) for bucket in counts.status] == [("closed", 1), ("open", 2)]
    assert [(bucket.value, bucket.count) for bucket in counts.branch] == [("W1", 2), ("W2", 1)]
