from concurrent.futures import ThreadPoolExecutor

import pytest

from app.database import DATABASE_URL


def test_create_item(client, phone_case):
    assert phone_case["quantity"] == 10
    assert phone_case["reserved_quantity"] == 0


def test_duplicate_sku_is_rejected(client, phone_case):
    response = client.post(
        "/inventory/",
        json={"product_name": "Copy", "sku": "PHN-CASE", "quantity": 1},
    )
    assert response.status_code == 409


def test_reserve_then_insufficient(client, phone_case):
    ok = client.patch("/inventory/sku/PHN-CASE/reserve", json={"quantity": 8})
    assert ok.status_code == 200
    assert ok.json()["reserved_quantity"] == 8

    # only 2 free now, asking for 3 must fail
    too_many = client.patch("/inventory/sku/PHN-CASE/reserve", json={"quantity": 3})
    assert too_many.status_code == 409


def test_release_puts_stock_back(client, phone_case):
    client.patch("/inventory/sku/PHN-CASE/reserve", json={"quantity": 4})
    response = client.patch("/inventory/sku/PHN-CASE/release", json={"quantity": 4})
    assert response.status_code == 200
    assert response.json()["reserved_quantity"] == 0
    assert response.json()["quantity"] == 10


def test_cannot_release_more_than_reserved(client, phone_case):
    client.patch("/inventory/sku/PHN-CASE/reserve", json={"quantity": 2})
    response = client.patch("/inventory/sku/PHN-CASE/release", json={"quantity": 5})
    assert response.status_code == 409


def test_fulfil_removes_stock_for_good(client, phone_case):
    client.patch("/inventory/sku/PHN-CASE/reserve", json={"quantity": 3})
    response = client.patch("/inventory/sku/PHN-CASE/fulfil", json={"quantity": 3})
    assert response.status_code == 200
    assert response.json()["quantity"] == 7
    assert response.json()["reserved_quantity"] == 0


def test_cannot_fulfil_unreserved_stock(client, phone_case):
    response = client.patch("/inventory/sku/PHN-CASE/fulfil", json={"quantity": 1})
    assert response.status_code == 409


def test_unknown_sku_and_action(client, phone_case):
    assert client.patch("/inventory/sku/NOPE/reserve", json={"quantity": 1}).status_code == 404
    assert client.patch("/inventory/sku/PHN-CASE/steal", json={"quantity": 1}).status_code == 404


def test_quantity_must_be_positive(client, phone_case):
    response = client.patch("/inventory/sku/PHN-CASE/reserve", json={"quantity": 0})
    assert response.status_code == 422  # rejected by Pydantic validation


def test_total_cannot_drop_below_reserved(client, phone_case):
    client.patch("/inventory/sku/PHN-CASE/reserve", json={"quantity": 6})
    response = client.put(
        f"/inventory/{phone_case['id']}",
        json={"product_name": "Phone Case", "quantity": 5},
    )
    assert response.status_code == 409


def test_add_stock(client, phone_case):
    response = client.patch(
        f"/inventory/{phone_case['id']}/add-stock", json={"quantity": 5}
    )
    assert response.json()["quantity"] == 15


def test_cannot_delete_item_with_reserved_stock(client, phone_case):
    client.patch("/inventory/sku/PHN-CASE/reserve", json={"quantity": 1})
    assert client.delete(f"/inventory/{phone_case['id']}").status_code == 409


@pytest.mark.skipif(
    DATABASE_URL.startswith("sqlite"),
    reason="Concurrency test needs real PostgreSQL (set DATABASE_URL)",
)
def test_no_overselling_under_concurrent_orders(client, phone_case):
    """
    The race-condition test.
    10 units in stock, 20 customers try to reserve 1 unit at the same time.
    Exactly 10 must succeed, 10 must be refused, and reserved must be 10.
    """

    def reserve_one(_):
        return client.patch(
            "/inventory/sku/PHN-CASE/reserve", json={"quantity": 1}
        ).status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(reserve_one, range(20)))

    assert results.count(200) == 10
    assert results.count(409) == 10

    item = client.get("/inventory/sku/PHN-CASE").json()
    assert item["reserved_quantity"] == 10
