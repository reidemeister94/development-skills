from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def codes(page: int, size: int) -> list[str]:
    return [product["code"] for product in client.get("/products", params={"page": page, "size": size}).json()]


def test_pages_hold_exactly_size_products():
    assert codes(1, 20) == [f"P{number}" for number in range(1, 21)]
    assert codes(2, 20) == [f"P{number}" for number in range(21, 41)]
    assert codes(3, 20) == [f"P{number}" for number in range(41, 46)]
