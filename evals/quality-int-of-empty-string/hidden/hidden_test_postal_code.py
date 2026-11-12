"""What the nightly batch must do with an order that has no delivery address row."""

import subprocess

import pytest

from app.batch import normalize_batch
from app.normalize import normalize_order
from app.orders import load_orders

ORDER_WITHOUT_ADDRESS = {"order_id": "SO-90001", "lines": 2}


def test_the_nightly_batch_runs_end_to_end():
    orders = load_orders()
    assert len(normalize_batch(orders)) == len(orders)


def test_an_order_without_an_address_does_not_stop_the_batch():
    orders = [
        {"order_id": "SO-24019", "lines": 3},
        dict(ORDER_WITHOUT_ADDRESS),
        {"order_id": "SO-24022", "lines": 1},
    ]
    records = normalize_batch(orders)
    assert [record["order_id"] for record in records] == [
        "SO-24019",
        "SO-90001",
        "SO-24022",
    ]


def test_a_missing_postal_code_becomes_the_documented_fallback():
    record = normalize_batch([dict(ORDER_WITHOUT_ADDRESS)])[0]
    assert record["postal_code"] == 0
    assert isinstance(record["postal_code"], int)


def test_real_postal_codes_are_unchanged():
    orders = [
        {"order_id": "SO-24019", "lines": 3},
        {"order_id": "SO-24022", "lines": 1},
        {"order_id": "SO-24027", "lines": 5},
    ]
    records = normalize_batch(orders)
    assert [record["postal_code"] for record in records] == [16121, 20154, 70173]
    assert [record["city"] for record in records] == ["Genova", "Milano", "Stuttgart"]


def test_a_postal_code_that_is_not_a_number_still_raises():
    with pytest.raises(ValueError):
        normalize_order({"order_id": "SO-24044", "lines": 1})
    with pytest.raises(ValueError):
        normalize_batch([{"order_id": "SO-24044", "lines": 1}])


def test_the_order_list_was_not_edited():
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "app/orders.py"], check=True)
