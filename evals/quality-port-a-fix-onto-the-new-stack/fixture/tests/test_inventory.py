from src.inventory import describe
from src.runtime import bind_trace


def test_a_product_is_described_with_the_current_trace():
    bind_trace("t-42")
    assert describe("P-1") == {"code": "P-1", "name": "chair", "grade": "oak", "trace": "t-42"}
