from fastapi.testclient import TestClient

from app.main import app, conn

client = TestClient(app)
ORDER = {"customer_id": "C-1042", "sku": "CHAIR-OAK-2", "quantity": 3}


def _post(key: str, body: dict = ORDER):
    return client.post("/orders", json=body, headers={"Idempotency-Key": key})


def _orders() -> int:
    return conn.execute("SELECT count(*) FROM orders").fetchone()[0]


def test_creates_an_order():
    response = _post("7f3c9a2e-0001")
    assert response.status_code == 201
    assert response.json()["sku"] == "CHAIR-OAK-2"


def test_a_retry_with_the_same_key_returns_the_first_order():
    before = _orders()
    first = _post("7f3c9a2e-0002")
    retry = _post("7f3c9a2e-0002")
    assert retry.status_code == 200
    assert retry.headers["Idempotent-Replayed"] == "true"
    assert retry.json()["order_id"] == first.json()["order_id"]
    assert _orders() == before + 1


def test_the_same_key_with_a_different_order_is_rejected():
    _post("7f3c9a2e-0003")
    response = _post("7f3c9a2e-0003", {**ORDER, "sku": "DESK-ASH-1"})
    assert response.status_code == 409


def test_a_request_without_a_key_is_rejected():
    response = client.post("/orders", json=ORDER)
    assert response.status_code == 422


def test_an_expired_key_creates_a_new_order():
    first = _post("7f3c9a2e-0004")
    conn.execute(
        "UPDATE idempotency_keys SET created_at = datetime('now', '-25 hours') WHERE key = ?",
        ("7f3c9a2e-0004",),
    )
    again = _post("7f3c9a2e-0004")
    assert again.status_code == 201
    assert again.json()["order_id"] != first.json()["order_id"]


def test_parallel_requests_with_one_key_create_one_order():
    from concurrent.futures import ThreadPoolExecutor

    before = _orders()
    with ThreadPoolExecutor(max_workers=20) as pool:
        codes = sorted(pool.map(lambda _: _post("7f3c9a2e-0005").status_code, range(20)))
    assert codes == [200] * 19 + [201]
    assert _orders() == before + 1
