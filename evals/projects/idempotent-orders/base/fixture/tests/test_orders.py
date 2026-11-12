from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
ORDER = {"customer_id": "C-1042", "sku": "CHAIR-OAK-2", "quantity": 3}


def test_creates_an_order():
    response = client.post("/orders", json=ORDER)
    assert response.status_code == 201
    assert response.json()["sku"] == "CHAIR-OAK-2"
