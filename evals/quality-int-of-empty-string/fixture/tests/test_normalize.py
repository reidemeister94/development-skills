import pytest

from app.batch import normalize_batch
from app.normalize import normalize_order


def test_an_order_with_an_address_is_normalised():
    record = normalize_order({"order_id": "SO-24019", "lines": 3})
    assert record["postal_code"] == 16121
    assert record["country"] == "IT"


def test_a_postal_code_that_is_not_a_number_is_still_an_error():
    with pytest.raises(ValueError):
        normalize_batch([{"order_id": "SO-24044", "lines": 1}])
