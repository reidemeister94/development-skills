from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_products_answers():
    assert client.get("/products").status_code == 200
