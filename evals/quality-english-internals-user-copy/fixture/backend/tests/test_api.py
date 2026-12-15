from typing import Any

from app.api import get_db, router
from fastapi import FastAPI
from fastapi.testclient import TestClient

SHIPMENT = {
    "id": 1,
    "customer": "Acme",
    "carrier": "Rossi",
    "destination": "Milano",
    "weight_t": 24,
}
BUONO = {
    "id": 7,
    "shipment_id": 1,
    "carrier": "Rossi",
    "destination": "Milano",
    "weight_t": 24,
    "confirmed": False,
}


class FakeDb:
    async def fetch(self, query: str, *args: Any) -> list[dict[str, Any]]:
        return [BUONO] if "FROM buoni" in query else [SHIPMENT]


def client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = FakeDb
    return TestClient(app)


def test_list_shipments() -> None:
    response = client().get("/shipments")
    assert response.status_code == 200
    assert response.json()[0]["carrier"] == "Rossi"


def test_list_buoni() -> None:
    response = client().get("/buoni")
    assert response.status_code == 200
    assert response.json()[0]["shipment_id"] == 1
