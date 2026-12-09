"""
Allocation: choosing ONE warehouse for a multi-item order and
reserving all items together (all-or-nothing).
"""
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.database import DATABASE_URL
from tests.conftest import add_stock, headers_for


def reserve(client, items, destination=None, headers=None):
    return client.post(
        "/allocations/reserve",
        json={"destination": destination, "items": items},
        headers=headers,
    )


def stock_of(client, sku, warehouse):
    rows = client.get(f"/inventory/?warehouse={warehouse}").json()
    row = next(r for r in rows if r["sku"] == sku)
    return row["quantity"], row["reserved_quantity"]


@pytest.fixture
def two_products(client, warehouses):
    """
    HYD: 10 phone cases, 5 chargers
    PUN: 10 phone cases, 0 chargers   (charger not stocked in Pune at all)
    """
    add_stock(client, "PHN-CASE", "Phone Case", "HYD", 10)
    add_stock(client, "PHN-CASE", "Phone Case", "PUN", 10)
    add_stock(client, "CHG-USB", "USB Charger", "HYD", 5)


# ---------------- choosing the warehouse ----------------

def test_multi_item_order_reserved_together(client, two_products):
    response = reserve(client, [{"sku": "PHN-CASE", "quantity": 2},
                                {"sku": "CHG-USB", "quantity": 1}])
    assert response.status_code == 200
    body = response.json()
    assert body["warehouse"]["code"] == "HYD"
    assert {i["sku"]: i["quantity"] for i in body["items"]} == {"PHN-CASE": 2, "CHG-USB": 1}
    assert body["items"][0]["product_name"] in ("Phone Case", "USB Charger")
    assert stock_of(client, "PHN-CASE", "HYD") == (10, 2)
    assert stock_of(client, "CHG-USB", "HYD") == (5, 1)


def test_prefers_warehouse_in_destination_city(client, two_products):
    body = reserve(client, [{"sku": "PHN-CASE", "quantity": 1}], destination="pune").json()
    assert body["warehouse"]["code"] == "PUN"


def test_falls_back_to_warehouse_that_has_everything(client, two_products):
    # Destination is Pune, but Pune has no chargers -> must ship from HYD
    body = reserve(client, [{"sku": "PHN-CASE", "quantity": 1},
                            {"sku": "CHG-USB", "quantity": 1}], destination="Pune").json()
    assert body["warehouse"]["code"] == "HYD"


def test_uses_second_warehouse_when_first_runs_out(client, two_products):
    reserve(client, [{"sku": "PHN-CASE", "quantity": 10}], destination="Hyderabad")
    body = reserve(client, [{"sku": "PHN-CASE", "quantity": 3}], destination="Hyderabad").json()
    assert body["warehouse"]["code"] == "PUN"


def test_no_single_warehouse_has_everything(client, two_products):
    # 15 phone cases exist in TOTAL (10 + 10), but not in ONE place with a charger
    response = reserve(client, [{"sku": "PHN-CASE", "quantity": 15},
                                {"sku": "CHG-USB", "quantity": 1}])
    assert response.status_code == 409


def test_all_or_nothing(client, two_products):
    """Charger request is too big -> the phone cases must NOT stay reserved."""
    response = reserve(client, [{"sku": "PHN-CASE", "quantity": 2},
                                {"sku": "CHG-USB", "quantity": 99}])
    assert response.status_code == 409
    assert stock_of(client, "PHN-CASE", "HYD") == (10, 0)
    assert stock_of(client, "PHN-CASE", "PUN") == (10, 0)


def test_unknown_products_listed(client, two_products):
    response = reserve(client, [{"sku": "NOPE-1", "quantity": 1},
                                {"sku": "PHN-CASE", "quantity": 1}])
    assert response.status_code == 404
    assert "NOPE-1" in response.json()["detail"]


def test_duplicate_sku_in_order_rejected(client, two_products):
    response = reserve(client, [{"sku": "PHN-CASE", "quantity": 1},
                                {"sku": "PHN-CASE", "quantity": 1}])
    assert response.status_code == 422


def test_empty_order_rejected(client, two_products):
    assert reserve(client, []).status_code == 422


# ---------------- release & fulfil ----------------

ORDER = [{"sku": "PHN-CASE", "quantity": 2}, {"sku": "CHG-USB", "quantity": 1}]


def test_release_puts_everything_back(client, two_products):
    reserve(client, ORDER)
    response = client.post("/allocations/release", json={"warehouse_code": "HYD", "items": ORDER})
    assert response.status_code == 200
    assert stock_of(client, "PHN-CASE", "HYD") == (10, 0)
    assert stock_of(client, "CHG-USB", "HYD") == (5, 0)


def test_fulfil_removes_stock_for_good(client, two_products):
    reserve(client, ORDER)
    response = client.post("/allocations/fulfil", json={"warehouse_code": "HYD", "items": ORDER})
    assert response.status_code == 200
    assert stock_of(client, "PHN-CASE", "HYD") == (8, 0)
    assert stock_of(client, "CHG-USB", "HYD") == (4, 0)


def test_cannot_release_more_than_reserved(client, two_products):
    reserve(client, [{"sku": "PHN-CASE", "quantity": 1}], destination="Hyderabad")
    response = client.post("/allocations/release",
                           json={"warehouse_code": "HYD", "items": ORDER})
    assert response.status_code == 409
    assert stock_of(client, "PHN-CASE", "HYD") == (10, 1)   # nothing changed


def test_release_at_unknown_warehouse(client, two_products):
    response = client.post("/allocations/release", json={"warehouse_code": "XXX", "items": ORDER})
    assert response.status_code == 404


# ---------------- permissions ----------------

def test_only_service_or_admin_can_allocate(client, two_products):
    items = [{"sku": "PHN-CASE", "quantity": 1}]
    assert reserve(client, items, headers=headers_for("staff")).status_code == 403
    assert reserve(client, items, headers=headers_for("customer")).status_code == 403
    assert reserve(client, items, headers=headers_for("service")).status_code == 200


# ---------------- concurrency (real PostgreSQL only) ----------------

needs_postgres = pytest.mark.skipif(
    DATABASE_URL.startswith("sqlite"),
    reason="Concurrency tests need real PostgreSQL (set DATABASE_URL)",
)


@needs_postgres
def test_no_overselling_under_concurrent_orders(client, warehouses):
    """10 in stock, 20 customers order 1 at the same moment -> exactly 10 succeed."""
    add_stock(client, "PHN-CASE", "Phone Case", "HYD", 10)

    def order(_):
        return reserve(client, [{"sku": "PHN-CASE", "quantity": 1}]).status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(order, range(20)))

    assert results.count(200) == 10
    assert results.count(409) == 10
    assert stock_of(client, "PHN-CASE", "HYD") == (10, 10)


@needs_postgres
def test_multi_item_orders_in_opposite_order_do_not_deadlock(client, warehouses):
    """
    Half the orders list Phone Case first, half list Charger first.
    Without a fixed lock order this can deadlock (PostgreSQL would kill
    one transaction -> 500 error). With sorted locking: no errors, and
    exactly 10 orders fit.
    """
    add_stock(client, "PHN-CASE", "Phone Case", "HYD", 10)
    add_stock(client, "CHG-USB", "USB Charger", "HYD", 10)

    def order(i):
        items = [{"sku": "PHN-CASE", "quantity": 1}, {"sku": "CHG-USB", "quantity": 1}]
        if i % 2:
            items.reverse()
        return reserve(client, items).status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(order, range(20)))

    assert 500 not in results
    assert results.count(200) == 10
    assert stock_of(client, "PHN-CASE", "HYD") == (10, 10)
    assert stock_of(client, "CHG-USB", "HYD") == (10, 10)
